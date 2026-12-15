import re
import subprocess
import time
from pathlib import Path
from peer import container, policy, report

ROOT=Path(__file__).resolve().parent

def sweep(setting):
    command=["docker","exec","-i","-e","RETRY_MINUTES="+str(setting["minutes"]),"-w","/app/immich/server",
             container("_immich"),"node","-"]
    with (ROOT/"retry-once.cjs").open("rb") as src:
        p=subprocess.run(command,stdin=src,capture_output=True,timeout=120,check=True)
    total=re.search(rb"Requeued total: (\d+)",p.stdout)
    if not total:
        raise ValueError("Missing completion count")
    return int(total[1])

def main():
    while True:
        try:
            setting=policy("retry")
            status=dict(mode="on" if setting["enabled"] else "off",minutes=setting["minutes"],poll_seconds=60)
            try:
                status.update(state="normal" if setting["enabled"] else "monitor-only",
                              count=sweep(setting) if setting["enabled"] else 0)
            except (OSError,ValueError,subprocess.SubprocessError) as err:
                status.update(state="probe-error",error=type(err).__name__)
            report("retry",status)
        except (OSError,ValueError,KeyError,subprocess.SubprocessError) as err:
            print("Retry control unavailable:",type(err).__name__,flush=True)
        time.sleep(60)

if __name__=="__main__":
    main()
