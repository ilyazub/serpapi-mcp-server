# Read web pages

Use `extract` when you already have a URL. Use `search` when you still have to find one.

Set `params.mode` to choose what to do. The `mode` next to `params` only sets how compact the response is.

| Goal | `params.mode` | You get |
| --- | --- | --- |
| Read one page | `scrape` (default) | The page as Markdown |
| List the URLs of a site | `map` | A list of URLs, without page text |
| Read several pages of one site | `crawl` | The text of each page under its URL |

Read one page:

```json
{"params": {"url": "https://docs.aws.amazon.com/lambda/latest/dg/configuration-response-streaming.html", "output": "md"}}
```

Read up to five pages of one site:

```json
{"params": {"url": "https://strandsagents.com/docs/", "mode": "crawl", "max_pages": 5, "output": "md"}}
```

- Set `max_pages` for every crawl. The default is 10 and the maximum is 100. Each page read counts as one search.
- Map a large site first, then read only the pages you need.
- `extract` does not run JavaScript. When a page comes back almost empty, look for the same content on another page.
- Link the page you read, not the site's home page.
