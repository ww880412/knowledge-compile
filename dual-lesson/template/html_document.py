"""Small HTML tree shared by structural lint and source-fidelity checks (stdlib only)."""
from html.parser import HTMLParser

class Node:
    def __init__(self, tag='', attrs=(), parent=None):
        self.tag, self.attrs, self.parent = tag, dict(attrs), parent
        self.children = []
    def has(self, name):
        return name in self.attrs.get('class', '').split()
    def all(self, predicate=lambda n: True):
        for child in self.children:
            if isinstance(child, Node):
                if predicate(child):
                    yield child
                yield from child.all(predicate)
    def text(self, exclude=()):
        return ''.join(c if isinstance(c, str) else ('' if c.tag in exclude else c.text(exclude)) for c in self.children)

class Document(HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.root = Node()
        self.current = self.root
        self.feed(source)
    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs, self.current)
        node.line = self.getpos()[0]
        self.current.children.append(node)
        if tag not in {'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}:
            self.current = node
    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)
    def handle_endtag(self, tag):
        node = self.current
        while node.parent:
            if node.tag == tag:
                self.current = node.parent
                return
            node = node.parent
    def handle_data(self, data):
        self.current.children.append(data)


def serialize(node):
    """Serialize the parsed lesson; JSON script text stays literal, text/attrs escape."""
    import html
    if isinstance(node,str): return html.escape(node,quote=False)
    content=''.join((c if isinstance(c,str) else serialize(c)) for c in node.children) if node.tag in {'script','style'} else ''.join(serialize(c) for c in node.children)
    if not node.tag:return content
    attrs=''.join(' '+k+('' if v is None else '="'+html.escape(str(v),quote=True)+'"') for k,v in node.attrs.items())
    if node.tag in {'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}:return '<'+node.tag+attrs+'>'
    return '<'+node.tag+attrs+'>'+content+'</'+node.tag+'>'
