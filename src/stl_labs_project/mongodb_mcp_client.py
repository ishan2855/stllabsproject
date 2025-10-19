# mongodb_mcp_client.py
"""
Python MCP Client for Official MongoDB MCP Server
"""

import anthropic
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
import os
import json
from dotenv import load_dotenv
from server_logging import logging
from constants import MODEL_ID, MONGODB_URL, DATABASE_NAME

load_dotenv()
logger = logging.getLogger(__file__)


class MongoDBMCPClient:
    def __init__(self):
        self.anthropic_client = anthropic.AsyncAnthropic(
            api_key=os.getenv("ANTHROPIC_API_KEY")
        )
        self.model = MODEL_ID
        self.session = None
        self.exit_stack = None

    async def connect(self):
        """Initialize MCP connection - call this once at startup"""
        from contextlib import AsyncExitStack

        self.exit_stack = AsyncExitStack()

        server_params = StdioServerParameters(
            command="npx",
            args=[
                "-y",
                "mongodb-mcp-server@latest",
                "--connection-string",
                "mongodb://localhost:27017/stllabs"
            ],
        )

        # Keep the connection open
        read, write = await self.exit_stack.enter_async_context(
            stdio_client(server_params)
        )
        self.session = await self.exit_stack.enter_async_context(
            ClientSession(read, write)
        )
        await self.session.initialize()

        logger.info("MongoDB MCP Client connected")

    async def disconnect(self):
        """Cleanup - call this at shutdown"""
        if self.exit_stack:
            await self.exit_stack.aclose()

    async def query(self, question: str):
        if not self.session:
            raise RuntimeError("Client not connected. Call connect() first.")

        # Get available tools
        tools_response = await self.session.list_tools()
        claude_tools = [{
            "name": tool.name,
            "description": tool.description,
            "input_schema": tool.inputSchema
        } for tool in tools_response.tools]

        # Initial message
        messages = [{"role": "user", "content": (
            f"Use connect tool to establish connect at {MONGODB_URL}/{DATABASE_NAME}. "
            f"{question}"
        )}]

        # Call Claude
        response = await self.anthropic_client.messages.create(
            model=self.model,
            max_tokens=4096,
            tools=claude_tools,
            messages=messages
        )

        # Tool use loop
        iteration = 0
        max_iterations = 20

        while response.stop_reason == "tool_use" and iteration < max_iterations:
            iteration += 1
            messages.append({
                "role": "assistant",
                "content": response.content
            })

            tool_results = []
            for block in response.content:
                if block.type == "tool_use":
                    try:
                        result = await self.session.call_tool(block.name, block.input)

                        result_text = ""
                        for content in result.content:
                            if hasattr(content, 'text'):
                                result_text += content.text

                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": result_text
                        })
                    except Exception as e:
                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": f"Error: {str(e)}",
                            "is_error": True
                        })

            messages.append({
                "role": "user",
                "content": tool_results
            })

            response = await self.anthropic_client.messages.create(
                model=self.model,
                max_tokens=4096,
                tools=claude_tools,
                messages=messages
            )

        final_answer = ""
        for block in response.content:
            if hasattr(block, 'text'):
                final_answer += block.text

        logger.info(f"Answer: {final_answer}")

        return json.dumps({
            "answer": final_answer,
            "iterations": iteration
        }, indent=4)