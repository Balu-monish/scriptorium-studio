"""Studio-only presentation rules. Keep editable document text intact."""
from pathlib import Path
import re
from scriptorium.names import MATCHER, DIRECTIVE

_PRIVATE = re.compile(r"^###!? [^\r\n]*", re.MULTILINE)
_START = re.compile(r"^@[\w-]+", re.MULTILINE)


def studioRoot(project):
    storage = project.storage.storagePath
    if not storage:
        return None
    book = Path(storage)
    if book.parent.name.casefold() != "books":
        return None
    root = book.parent.parent
    if root == MATCHER.root or (root / "project.yaml").is_file():
        return root
    return None


def usesMentions(project):
    """True if the project is a book of the open Studio project, so @handles name lore pages."""
    storage = project.storage.storagePath
    return bool(MATCHER.root and storage and MATCHER.root in Path(storage).resolve().parents)


def countSource(project, text):
    if "###" not in text and "@" not in text:
        return text
    root = studioRoot(project)
    if not root:
        return text
    text = _PRIVATE.sub("", text)
    if "@" not in text:
        return text
    if root == MATCHER.root:
        text = MATCHER.expand(text)
    # The native counter drops every line starting with @. Keep unresolved prose.
    return _START.sub(lambda hit: hit[0] if DIRECTIVE.match(text[hit.start():hit.end()+1]) else hit[0][1:], text)


def exportText(project, text):
    """Replace resolved @handles with lore names in text novelWriter is about to export."""
    if "@" in text and usesMentions(project):
        return MATCHER.expand(text)
    return text


class ProseLine(str):
    """A line novelWriter must read as prose although it starts with '@'.

    novelWriter reads every line that starts with '@' as a keyword line. In Studio
    books a line can start with a lore mention ("@kael came home."). The hooks hand
    novelWriter this str subclass instead of changing its branch conditions: it
    answers False to startswith('@'), and anything derived from it is a plain str.
    """

    __slots__ = ()

    def startswith(self, prefix, *args):
        if isinstance(prefix, tuple):
            return any(self.startswith(p, *args) for p in prefix)
        if prefix.startswith("@") and not args:
            return False
        return str.startswith(self, prefix, *args)


class ExportRules:
    """Studio rules for one document export: private scene titles and @ prose lines."""

    def __init__(self, privateScenes, mentions):
        self.privateScenes = privateScenes
        self.mentions = mentions

    @classmethod
    def forProject(cls, project, isNovel):
        privateScenes = bool(isNovel and studioRoot(project))
        mentions = usesMentions(project)
        return cls(privateScenes, mentions) if privateScenes or mentions else None

    def line(self, line):
        """An unresolved leading @handle is prose: never let novelWriter discard its line."""
        if self.mentions and line.startswith("@") and not DIRECTIVE.match(line):
            return ProseLine(line)
        return line

    def scene(self, title, fmt):
        """Keep custom scene separators, but never feed a private title to the formatter."""
        if not self.privateScenes:
            return title, fmt
        from novelwriter.constants import nwHeadFmt
        return "", fmt.replace(nwHeadFmt.TITLE, "").strip()
