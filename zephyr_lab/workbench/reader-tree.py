"""Convert the editor's rendered Markdown to passive, serializable document nodes."""
from html.parser import HTMLParser
import json
import sys


class Reader(HTMLParser):
    tags = set("h1 h2 h3 h4 h5 h6 p br hr em strong del s mark sub sup code pre kbd blockquote ul ol li table thead tbody tr th td a img details summary".split())
    skip = {"script", "style", "template", "iframe", "object", "svg", "math"}
    void = {"img", "br", "hr"}

    def __init__(self):
        super().__init__()
        self.root = []
        self.stack = [("", self.root)]
        self.ignored = []

    def handle_starttag(self, tag, attrs):
        if tag in self.skip:
            self.ignored.append(tag)
        if self.ignored or tag not in self.tags:
            return
        attrs = dict(attrs)
        props = {}
        if tag == "a":
            props["link"] = attrs.get("data-href") or attrs.get("href") or ""
        if tag == "img":
            props["alt"] = attrs.get("alt") or "Obrázek"
            props["link"] = attrs.get("data-src") or attrs.get("src") or ""
        if tag.startswith("h") and attrs.get("id"):
            props["id"] = attrs["id"]
        if tag == "ol" and (attrs.get("start") or "").isdigit():
            props["start"] = attrs["start"]
        children = []
        self.stack[-1][1].append([tag, props, children])
        if tag not in self.void:
            self.stack.append((tag, children))

    def handle_endtag(self, tag):
        if self.ignored:
            if self.ignored[-1] == tag:
                self.ignored.pop()
            return
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                break

    def handle_data(self, value):
        if not self.ignored:
            self.stack[-1][1].append(value)


if __name__ == "__main__":
    reader = Reader()
    reader.feed(sys.stdin.read())
    reader.close()
    json.dump(reader.root, sys.stdout, ensure_ascii=False)
