# SerpApi power for Kiro

Gives [Kiro](https://kiro.dev) live results from Google, Bing, YouTube, Amazon, Google Maps and 100+ other engines through the hosted SerpApi MCP server.

1. Get an API key at [serpapi.com/manage-api-key](https://serpapi.com/manage-api-key).
2. Run `export SERPAPI_API_KEY="your-key"`, then start Kiro from the same shell.
3. In Kiro, open **Powers**, select **Add Custom Power**, then **Import power from a repository URL**, and enter `https://github.com/serpapi/serpapi-mcp/tree/main/kiro-power`. Older versions call this option **Import power from GitHub**.
4. Approve `SERPAPI_API_KEY` when Kiro asks.

Then try: "Find three highly rated coffee shops near the Seattle Convention Center."

[POWER.md](POWER.md) tells the agent how to search. The files in [steering](steering) cover the engines and reading web pages.
