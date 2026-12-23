## AI Use Disclosure

InvestEdge uses AI to write explanations and answers. This page says where, how, and what it cannot do.

### Where AI is used

- **Chat assistant ("Market Brain") and multi-step analysis.** A large language model (by default OpenAI's open-weight gpt-oss-120b, served by Groq, with Google Gemini as an optional fallback) reads your question, calls tools that fetch prices and indicators, and writes a reply.
- **News and filings answers.** Documents are matched to your question with a local embedding model, and the language model writes an answer from the matched text. If nothing relevant is found, the service says so and does not answer.
- **Summaries on analysis screens.** Short text built from the indicators shown next to it.

### Where AI is not used

- Prices, indicators, backtest results and the signal ledger are computed by code from market data. They are not written by a language model.
- No person reviews individual AI answers before you see them.

### Limits you should know

- **AI can be wrong.** It can misread data, invent details or sound more certain than it should. Check important facts against the cited sources and the exchange.
- **Citations show where text came from, not that the claim is true.**
- **Scores are not probabilities.** The earnings "setup score" is a heuristic. It has not been calibrated, so we do not call it a probability or a forecast.
- **Backtests are limited.** They ignore survivorship bias, taxes, impact cost and unadjusted corporate actions. Past results do not indicate future returns.
- **Small samples mislead.** The track record screen warns when there are fewer than 30 resolved signals.
- **Unavailable data stays unavailable.** If a data source fails we show "Data unavailable", with the source and time, and never a placeholder number.
- **Our own tests are limited.** Retrieval quality is measured on a small synthetic test set. Language-model answer quality has not yet been measured on real traffic.

### Not advice

AI output is for research and education. InvestEdge is not a SEBI-registered Research Analyst or Investment Adviser, and nothing here is a recommendation.

### Reporting a problem

If an answer looks wrong or unsafe, email {{CONTACT_EMAIL}} with the trace ID shown under the answer.

Last updated: {{LEGAL_DATE}}
