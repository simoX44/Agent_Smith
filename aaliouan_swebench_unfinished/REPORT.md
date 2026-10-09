Heeey guys, wassup?

Yeah I took a little bit of time before making my branck sorry :)

So what do we have in this repo is what I did until now, everythin is a draft,
so forget about clean error handled functions, what is here is just to test
if the architecture can work or not, if it do work, then I will pass to details and
start cleaning that up.

## How it works in short:

### docker_manager.py     (works)
contains DockerManager. It is the class responsible of fetching the images, building the container,
and executing commands inside it. it is used by 'SWEBenchServer'

### swebench_server.py    (works)
contains SWEBenchServer. It is the class responsible of the... server, yeah obviously. It add tools to the swebench
start the server, (fastmcp handles the requests), quitting the servre with CTRL + C will handle the removing of containers

### providers.py     (not tested yet)
Did that today, these are the providers available, I use a template that have a parent class Provider + 2 child class

OpenAiCompatibleProvider --> openrouter, togetherai, groq
GoogleAiStudioProvider --> google_ai_studio

there is also the function get_provider() that will return the right provider based on the url given by the user in the command line

### parsing (works and used by other files)
This is a helper file that parse, here are it's functions:


ParsingError --> class for raising errors

def parse_task_file(task_file: str) -> SWEBenchTaskInput:
"""parse the taskfile given by the user (the file path)"""

def parse_agent_args(program: str) -> argparse.Namespace:
	"""parse the cli arguments given when running the swebench agent program"""

def parse_server_args(program: str) -> argparse.Namespace:
	"""parse the cli arguments given when running the server agent program"""

def get_provider_name(url: str) -> str:
	"""return the provider name based on the url given by the user.
	used by get_api_key() (same file) and get_provider() (provider.py)"""

def get_api_key(url: str) -> list[str]:
	"""Based on the url given by the user, return a list of all the api keys,
	present in the environement, of this provider.
	ex: https://openrouter.ai/v1
	provider_name = openrouter
	evirnoment variables that are accepted will be:
	OPENROUTER_API_KEY_1
	OPENROUTER_API_KEY_2
	OPENROUTER_API_KEY_3
	....
	"""

### __main__.py
A draft main that contains the base of the architecture, for now there is the parsing of arguments, task file
api keys, and provider. It calls main_loop at then end but the function is unstarted yet.



That's it for now, this is what I did this week, if you have any question or doubt about the architecture tell me,
i'm availble on discord.

salamoualaikoum :)