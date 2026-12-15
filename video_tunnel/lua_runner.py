"""Child process for one script invocation in the isolated Lua environment."""
import os
import resource
from pathlib import Path

script = str(Path(__file__).with_name("sandbox.lua"))
resource.setrlimit(resource.RLIMIT_AS,(48*1024**2,48*1024**2))
resource.setrlimit(resource.RLIMIT_CPU,(1,2))
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
resource.setrlimit(resource.RLIMIT_FSIZE,(0,0))
resource.setrlimit(resource.RLIMIT_NOFILE,(16,16))
if os.geteuid()==0:
    os.setgroups([])
    os.setgid(65534)
    os.setuid(65534)
os.execv("/usr/bin/lua5.4",["lua5.4",script])
