import os
import subprocess

import sqlalchemy
from sqlalchemy import text


def commands(user_input, cursor, filename):
    # ruleid: d3a-python-subprocess-shell-true
    subprocess.run(f"convert {filename} out.png", shell=True)
    # ruleid: d3a-python-subprocess-shell-true
    subprocess.Popen("ls " + user_input, shell=True)
    # ok: d3a-python-subprocess-shell-true
    subprocess.run("ls -la", shell=True)
    # ok: d3a-python-subprocess-shell-true
    subprocess.run(["convert", filename, "out.png"])

    # ruleid: d3a-python-os-system
    os.system("rm -rf " + user_input)
    # ok: d3a-python-os-system
    os.system("uptime")

    # ruleid: d3a-python-eval
    eval(user_input)
    # ok: d3a-python-eval
    eval("1 + 1")

    # ruleid: d3a-python-sql-string-building
    cursor.execute(f"SELECT * FROM users WHERE name = '{user_input}'")
    # ruleid: d3a-python-sql-string-building
    cursor.execute("SELECT * FROM users WHERE id = %s" % user_input)
    # ruleid: d3a-python-sql-string-building
    cursor.execute(text(f"DELETE FROM t WHERE id = {user_input}"))
    # ok: d3a-python-sql-string-building
    cursor.execute("SELECT * FROM users WHERE id = %s", (user_input,))
    # ok: d3a-python-sql-string-building
    cursor.execute(sqlalchemy.text("SELECT 1"))
