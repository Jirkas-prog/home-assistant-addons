"""Register a dialog handler in the pinned code-server web workbench's embedder API."""
from pathlib import Path
from hashlib import sha256
import re
import sys

bundle, reader = map(Path, sys.argv[1:])
script = bundle.read_text()
anchor = r'workspaceProvider:[\w$]+\.create\(([\w$]+)\),urlCallbackProvider:'
def register(match):
    return ('commands:[...(' + match[1] + '.commands??[]),'
            '{id:"zephyrLab.displayReader",handler:zephyrLabDisplayReader}],'
            + match[0])
script, count = re.subn(anchor, register, script)
if count != 1:
    sys.exit("Could not uniquely locate code-server web workbench creation")
bundle.write_text(reader.read_text() + '\n' + script)

# code-server's URL normally changes only when its own upstream version changes.
# Give existing tablet tabs a fresh URL for the modified bundle after an update.
page = bundle.with_name('workbench.html')
html = page.read_text()
anchor = '/workbench/workbench.js"'
if html.count(anchor) != 1:
    sys.exit("Could not uniquely locate the workbench module URL")
version = sha256(bundle.read_bytes()).hexdigest()[:12]
page.write_text(html.replace(anchor, '/workbench/workbench.js?reader=' + version + '"'))
