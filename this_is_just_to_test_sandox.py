from sandbox.config import SandboxConfig
from sandbox.sandbox import Sandbox

config = SandboxConfig()
sandbox = Sandbox(config)

# test 1 — normal code
print("Test 1 - normal code:")
result = sandbox.execute("print('hello from sandbox')")
print(result)

# test 2 — allowed import
print("Test 2 - allowed import:")
result = sandbox.execute("import math\nprint(math.pi)")
print(result)

# test 3 — blocked import
print("Test 3 - blocked import:")
result = sandbox.execute("import os")
print(result)

# test 4 — blocked builtin
print("Test 4 - blocked builtin:")
result = sandbox.execute("open('test.txt', 'w')")
print(result)

# test 5 — final_answer
print("Test 5 - final_answer:")
result = sandbox.execute("final_answer(42)")
print(result)

# test 6 — timeout
print("Test 6 - timeout:")
result = sandbox.execute("while True: pass")
print(result)



# test 7 — network block
print("Test 7 - network block:")
result = sandbox.execute("import socket\nsocket.create_connection(('google.com', 80))")
print(result)

# test 8 — path restriction
print("Test 8 - path restriction:")
result = sandbox.execute("open('/etc/passwd', 'r')")
print(result)
