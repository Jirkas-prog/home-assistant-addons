# Sourced from the student's .bashrc. Respect other project environments.
if [[ $- == *i* && ${VIRTUAL_ENV:-/opt/venv} == /opt/venv ]] && ! declare -F deactivate >/dev/null; then
    # The build tools already put this directory first. Let activate own that entry
    # so deactivate restores the shell's original system Python.
    PATH=${PATH#/opt/venv/bin:}
    source /opt/venv/bin/activate
fi
