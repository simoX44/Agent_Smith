settings = {"value": "original"}

def show():
    return settings["value"]

print(show())  # original
namespace = show.__globals__
namespace["settings"]["value"] = "changed"

print(show())  # changed
