from pydantic import Field, BaseModel, model_validator
from pathlib import Path


class SWEBenchTaskInput(BaseModel):
	"""Input for a SWE-bench task, provided by the moulinette.
	Your agent receives this and must produce a git patch that fixes
	the issue.
	"""
	instance_id: str = Field(..., description="SWE-bench instance\
	                         identifier (e.g.,'sympy__sympy-23534')")
	problem_statement: str = Field(..., description="The GitHub issue\
	                               description, what needs to be fixed")
	docker_image: str = Field(..., description="Full Docker image name\
	                          to pull (e.g.,'swebench/sweb.eval.x86_64.\
	                          sympy_1776_sympy-23534:latest')")
	eval_script: str = Field(..., description="Bash script to run\
	                         inside the container to evaluate the patch")
	hints_text: str = Field(default="", description="Optional hints\
	                        about the issue (may be empty)")
	repo: str = Field(default="", description="Repository name\
	                  (e.g., 'sympy/sympy')")

	# commented for now bcs I don't use the directory yet

	# @model_validator(mode="after")
	# def validate_input(self) -> 'SWEBenchTaskInput':
	# 	if not os.path.isdir(self.repo):
	# 		raise NotADirectoryError(f"Error: directory {self.repo} not found")
	# 	return self


class Args(BaseModel):
	task_file: Path = Field(..., description="path to the json task input")
	output: Path = Field(..., description="output path")
	model_name: str = Field(..., description="name of the model that should"
						                     "be used. It must be free!")
	provider_url: str = Field(..., description="LLM API provider url")
	mcp_server: str = Field(..., description="mcp server that the agent "
						                     "will pass to sandbox")
