# Choose an engine

All engines go through the `search` tool. The table lists the parameters you need most. Read `serpapi://engines/<engine>` for the rest, and `serpapi://engines` for the full list.

| Question | Engine | Main parameters | Results are in |
| --- | --- | --- | --- |
| Any web question | `google_light` | `q` | `organic_results` |
| Answer boxes, knowledge panels | `google` | `q` | `answer_box`, `knowledge_graph`, `organic_results` |
| News | `google_news_light` | `q` | `news_results` |
| Local businesses | `google_maps` | `q`, `location`, `z` | `local_results`, or `place_results` for a single place |
| Reviews of a place | `google_maps_reviews` | `data_id` or `place_id` from `google_maps` | `reviews` |
| Product prices across stores | `google_shopping_light` | `q`, `min_price`, `max_price` | `shopping_results` |
| Products in one store | `amazon`, `walmart`, `ebay` | `k`, `query`, `_nkw` | `organic_results` |
| Flights | `google_flights` | `departure_id`, `arrival_id`, `outbound_date`, `return_date` | `best_flights`, `other_flights` |
| Hotels | `google_hotels` | `q`, `check_in_date`, `check_out_date` | `properties` |
| Jobs | `google_jobs` | `q`, `location` | `jobs_results` |
| Papers | `google_scholar` | `q`, `as_ylo` for the first year | `organic_results` |
| Patents | `google_patents` | `q`, `assignee`, `inventor` | `organic_results` |
| Search interest over time | `google_trends` | `q`, `geo`, `date` | `interest_over_time` |
| Videos | `youtube` | `search_query` | `video_results` |
| Images | `google_images_light` | `q` | `images_results` |
| A second web index | `bing`, `duckduckgo` | `q` | `organic_results` |

## Parameters that change results

- `gl` sets the country and `hl` the language, for example `gl=de` and `hl=de`.
- `location` takes a city, a region or a country, for example `Austin, Texas, United States`. It rejects addresses and landmarks: put those in `q`.
- Dates are `YYYY-MM-DD`.
- For a one-way flight, set `type` to `2` and leave out `return_date`.
- Airports are IATA codes, for example `AUS`.

## Examples

Coffee shops near a landmark:

```json
{"params": {"engine": "google_maps", "q": "coffee near Seattle Convention Center", "output": "md"}}
```

Coffee shops in a city:

```json
{"params": {"engine": "google_maps", "q": "coffee", "location": "Austin, Texas, United States", "z": 14, "output": "md"}}
```

A round trip:

```json
{"params": {"engine": "google_flights", "departure_id": "AUS", "arrival_id": "SEA", "outbound_date": "2027-03-08", "return_date": "2027-03-12", "output": "md"}}
```

Headphones under $200:

```json
{"params": {"engine": "google_shopping_light", "q": "noise cancelling headphones", "max_price": 200, "gl": "us", "output": "md"}}
```
