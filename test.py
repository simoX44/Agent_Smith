from fastmcp import Client
from fastmcp.client.transports import StdioTransport
import asyncio
import json

async def main():
    
    async with Client(
        StdioTransport("uv",["run","just_test.py"], keep_alive=False),
        timeout=30.0,
    ) as client:


        

        future =  asyncio.create_task(client.list_tools())
        li_res = asyncio.create_task(client.list_resources())
        result = await future
        list_res = await li_res

        # data = [json.dumps(re.model_dump(mode='json'), indent=2) for re in result]
        # print(data)
        #
        # print("__------------------------------__")
        # print([json.dumps(li.model_dump(), indent=2) for li in list_res])

        print("Tools:", future)
        print("---------------------------------")
        print("Resources:", li_res)




if __name__ == "__main__":
    loop = None
    loop = asyncio.new_event_loop()
    loop.run_until_complete(main())
