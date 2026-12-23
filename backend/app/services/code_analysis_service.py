import ast
import base64
from dataclasses import dataclass

import httpx

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)
settings = get_settings()

# Extension -> tree-sitter grammar name, for languages handled via
# tree-sitter rather than Python's own `ast` module. Kept as an explicit
# allowlist rather than "try every grammar" so an unsupported extension
# fails fast and predictably.
_TREE_SITTER_LANGUAGES = {
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".go": "go",
}

# Tree-sitter node types that represent a function/class-like declaration,
# per language — grammars don't share node-type names, so this has to be
# maintained per language rather than one generic query.
_FUNCTION_NODE_TYPES = {
    "javascript": {"function_declaration", "method_definition", "arrow_function"},
    "typescript": {"function_declaration", "method_definition", "arrow_function"},
    "tsx": {"function_declaration", "method_definition", "arrow_function"},
    "go": {"function_declaration", "method_declaration"},
}
_CLASS_NODE_TYPES = {
    "javascript": {"class_declaration"},
    "typescript": {"class_declaration", "interface_declaration"},
    "tsx": {"class_declaration", "interface_declaration"},
    "go": {"type_spec"},  # Go has no classes; struct/interface type decls are the closest analogue
}


@dataclass
class FileAnalysis:
    path: str
    language: str
    function_count: int
    class_count: int
    line_count: int
    imports: list[str]
    functions: list[str]
    complexity_flag: bool  # True if this file looks large/complex enough to warrant caution


class CodeAnalysisService:
    """Module: Code Analysis Agent (Agent 1 in the full vision) — static
    analysis of the source itself, distinct from every other agent which
    reasons over *history* (commits/PRs) or *runtime* (traces/incidents)
    about the code.

    Python uses the standard `ast` module (exact, zero extra dependencies).
    JS/TS/Go use tree-sitter grammars (`_TREE_SITTER_LANGUAGES` above) —
    real parsers, not regex heuristics, but with per-language node-type
    mappings that are less battle-tested than `ast`'s Python support. Other
    languages (Java, C++, Rust, ...) aren't wired up; adding one is: add
    its grammar to `_TREE_SITTER_LANGUAGES`, add its function/class node
    types to the two dicts above, install `tree-sitter-<language>`.
    """

    def __init__(self, token: str | None = None):
        self._token = token or settings.github_token
        self._ts_parsers: dict[str, object] = {}  # lazily built, one per language

    async def fetch_file_content(self, owner: str, repo: str, path: str, ref: str = "main") -> str:
        async with httpx.AsyncClient(base_url=settings.github_api_url, timeout=30) as client:
            response = await client.get(
                f"/repos/{owner}/{repo}/contents/{path}",
                params={"ref": ref},
                headers={"Authorization": f"Bearer {self._token}", "Accept": "application/vnd.github+json"},
            )
            response.raise_for_status()
            data = response.json()
            return base64.b64decode(data["content"]).decode("utf-8", errors="replace")

    def analyze_python_source(self, path: str, source: str) -> FileAnalysis:
        try:
            tree = ast.parse(source)
        except SyntaxError as exc:
            logger.warning("code_analysis_parse_failed", path=path, error=str(exc))
            return FileAnalysis(
                path=path, language="python", function_count=0, class_count=0,
                line_count=len(source.splitlines()), imports=[], functions=[], complexity_flag=False,
            )

        functions = [n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        classes = [n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
        imports: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.append(node.module)

        line_count = len(source.splitlines())
        complexity_flag = line_count > 500 or len(functions) > 25

        return FileAnalysis(
            path=path,
            language="python",
            function_count=len(functions),
            class_count=len(classes),
            line_count=line_count,
            imports=sorted(set(imports)),
            functions=functions,
            complexity_flag=complexity_flag,
        )

    def _get_tree_sitter_parser(self, language: str):
        """Lazily imports tree-sitter (and the per-language grammar) only
        when a non-Python file is actually analyzed — keeps `import
        app.services.code_analysis_service` cheap for the common Python-only
        case, same reasoning as CrossEncoderReranker's lazy torch import.
        """
        if language in self._ts_parsers:
            return self._ts_parsers[language]

        from tree_sitter import Parser
        from tree_sitter_languages import get_language

        parser = Parser()
        parser.set_language(get_language(language))
        self._ts_parsers[language] = parser
        return parser

    def analyze_tree_sitter_source(self, path: str, source: str, language: str) -> FileAnalysis:
        try:
            parser = self._get_tree_sitter_parser(language)
            tree = parser.parse(source.encode("utf-8"))
        except Exception as exc:  # noqa: BLE001 - grammar not installed, parse failure, etc.
            logger.warning("code_analysis_tree_sitter_failed", path=path, language=language, error=str(exc))
            return FileAnalysis(
                path=path, language=language, function_count=0, class_count=0,
                line_count=len(source.splitlines()), imports=[], functions=[], complexity_flag=False,
            )

        function_types = _FUNCTION_NODE_TYPES.get(language, set())
        class_types = _CLASS_NODE_TYPES.get(language, set())
        functions: list[str] = []
        class_count = 0

        def walk(node):
            nonlocal class_count
            if node.type in function_types:
                name_node = node.child_by_field_name("name")
                functions.append(name_node.text.decode("utf-8") if name_node else "<anonymous>")
            elif node.type in class_types:
                class_count += 1
            for child in node.children:
                walk(child)

        walk(tree.root_node)

        line_count = len(source.splitlines())
        complexity_flag = line_count > 500 or len(functions) > 25

        return FileAnalysis(
            path=path,
            language=language,
            function_count=len(functions),
            class_count=class_count,
            line_count=line_count,
            imports=[],  # import extraction is per-grammar work not yet done for JS/TS/Go
            functions=functions,
            complexity_flag=complexity_flag,
        )

    async def analyze_file(self, owner: str, repo: str, path: str, ref: str = "main") -> FileAnalysis | None:
        source = await self.fetch_file_content(owner, repo, path, ref)

        if path.endswith(".py"):
            return self.analyze_python_source(path, source)

        for ext, language in _TREE_SITTER_LANGUAGES.items():
            if path.endswith(ext):
                return self.analyze_tree_sitter_source(path, source, language)

        logger.info("code_analysis_unsupported_language", path=path)
        return None
