"""Repository-scoped filesystem tools for Theater Ghost.

This is an interim local adapter with an MCP-compatible operation boundary. It
intentionally exposes no delete operation and can be replaced by an MCP client
without changing the model-facing tool schema.
"""


from pathlib import Path
from typing import Any


class GhostFilesystemError(ValueError):
    """Raised when a filesystem request violates the allowed boundary."""


class GhostFilesystem:
    """Allow list, read, write, and append operations across approved root folders."""

    ALLOWED_OPERATIONS = frozenset({"list", "read", "write", "append"})
    MAX_LIST_ENTRIES = 200

    def __init__(self, roots: dict[str, str | Path]):
        # Map approved folder names to resolved Path objects.
        self.roots = {}
        for name, root_path in roots.items():
            resolved = Path(root_path).resolve()
            if not resolved.is_dir():
                raise GhostFilesystemError(f"Root '{name}' at '{resolved}' does not exist")
            self.roots[name] = resolved

    def _safe_path(self, root_name: str, relative_path: str | Path) -> Path:
        if root_name not in self.roots:
            raise GhostFilesystemError(f"Root '{root_name}' is not in allowed roots: {list(self.roots.keys())}")

        if not isinstance(relative_path, (str, Path)):
            raise GhostFilesystemError("path must be a relative string")

        # Accept Windows-style backslashes on every OS, so copied paths work once deployed on Linux.
        requested = Path(str(relative_path).replace("\\", "/"))
        if requested.is_absolute():
            raise GhostFilesystemError("absolute paths are not allowed")

        base_dir = self.roots[root_name]
        candidate = (base_dir / requested).resolve(strict=False)
        try:
            candidate.relative_to(base_dir)
        except ValueError as exc:
            raise GhostFilesystemError(f"path escapes allowed root '{root_name}'") from exc
        return candidate

    def execute(
        self,
        operation: str,
        path: str,
        root: str = "Ghost_home",
        content: str | None = None,
    ) -> dict[str, Any]:
        if operation not in self.ALLOWED_OPERATIONS:
            raise GhostFilesystemError(
                "unsupported operation; only list, read, write, and append are available"
            )

        safe_path = self._safe_path(root, path)
        if operation == "list":
            if not safe_path.is_dir():
                raise GhostFilesystemError(f"'{path}' is not a folder in '{root}'")
            children = sorted(safe_path.iterdir(), key=lambda child: (child.is_file(), child.name.lower()))
            entries = [
                {"name": child.name, "type": "folder" if child.is_dir() else "file"}
                for child in children[:self.MAX_LIST_ENTRIES]
            ]
            return {
                "operation": operation,
                "root": root,
                "path": path,
                "entries": entries,
                "truncated": len(children) > self.MAX_LIST_ENTRIES,
            }

        if safe_path.is_dir():
            raise GhostFilesystemError(
                f"'{path}' is a folder in '{root}'; use list to see its contents"
            )

        if operation == "read":
            if not safe_path.is_file():
                raise GhostFilesystemError(f"file does not exist in '{root}'")
            try:
                content = safe_path.read_text(encoding="utf-8")
            except UnicodeDecodeError as exc:
                raise GhostFilesystemError(f"'{path}' is not a UTF-8 text file") from exc
            return {
                "operation": operation,
                "root": root,
                "path": path,
                "content": content,
            }

        if not isinstance(content, str):
            raise GhostFilesystemError("content is required for write and append")

        safe_path.parent.mkdir(parents=True, exist_ok=True)
        mode = "w" if operation == "write" else "a"
        with safe_path.open(mode, encoding="utf-8") as file:
            file.write(content)

        return {
            "operation": operation,
            "root": root,
            "path": path,
            "bytes": len(content.encode("utf-8")),
        }

    def tool_result(self, arguments: dict[str, Any]) -> dict[str, Any]:
        """Execute model arguments and return a serializable success/error result."""
        try:
            return {"ok": True, **self.execute(**arguments)}
        except (GhostFilesystemError, OSError) as exc:
            return {"ok": False, "error": str(exc)}