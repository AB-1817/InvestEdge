## Privacy Notice

**Draft for legal review.** This notice explains how {{OPERATOR_NAME}} ("we", the data fiduciary under India's Digital Personal Data Protection Act, 2023) handles personal data in InvestEdge. Have it reviewed by a qualified lawyer before launch.

### 1. What we collect and why

- **Account data.** Your email address and a user ID, handled by our authentication provider (Supabase). Purpose: sign you in.
- **Chat history.** The messages you send to the assistant and its replies, stored under your user ID. Purpose: keep context across a conversation. We keep at most 20 messages of context per conversation and at most 200 conversations per user; the oldest are deleted first.
- **Saved portfolio.** When you save holdings in the Portfolio tool, we store each symbol, quantity and average buy price under your user ID, along with the time you last opened the portfolio page. Purpose: show your portfolio, and the headlines and NSE filings for those stocks, each time you return, and mark what is new since your last visit. Only you can see it. You can delete it at any time with **Delete saved portfolio** on that page. If you type holdings into chat, they become part of your chat history.
- **Saved mutual funds.** When you save funds on the Mutual funds page, we store each scheme code, the units you hold and your average purchase NAV under your user ID. Purpose: show what they are worth and how they compare with their category. Only you can see them, and they are not sent to an AI provider. You can delete them at any time with **Delete all saved funds** on that page.
- **Broker connection (optional).** If you connect a broker, we store its access token encrypted. The app has no screen for this yet; connecting and removing a broker is done through the API, and you can ask us to remove it by email. Purpose: fetch your data from that broker.
- **Usage records.** For each AI call: your user ID, the endpoint, the model, token counts, latency, cost estimate and any error message. These do not contain your message text. Purpose: enforce daily usage budgets and monitor reliability.
- **Technical data.** Request logs with a request ID. Your IP address is used for rate limiting and held in short-lived counters.
- **Browser storage.** Your sign-in session, your light/dark choice and whether you finished the product tour are kept in your browser's local storage. We do not use advertising or analytics cookies or trackers. Fonts are served with the app itself, not from a third-party font service.

We do not sell personal data.

### 2. Who else receives it

- **Supabase** (authentication, and database hosting if used) processes account data.
- **Groq** (AI model provider) receives your message and the market context needed to answer it. Your saved holdings are sent to it only when you ask for AI commentary on the Portfolio page. If the operator has configured a fallback, **Google** (Gemini API) may receive them instead when Groq is unavailable. Do not enter information you would not want sent to an AI provider.
- **Cloud hosting providers** run the service and store its database.
- **Error monitoring** (Sentry) and tracing are used only if the operator switches them on. Request bodies, cookies, query strings and user details are removed before an event is sent.
- **Market-data providers** receive the stock symbols needed to answer a request, not your identity.

Some of these providers are outside India, so your data may be transferred abroad.

### 3. Your rights

Under the DPDP Act you may ask us to:
- tell you what personal data we hold about you;
- correct or complete it;
- erase it;
- respond to a grievance, and nominate another person to exercise your rights if you die or become unable to.

You can delete your saved portfolio from the Portfolio page and your saved funds from the Mutual funds page. **Current limitation:** there is no self-service button for deleting your account or chat history yet. Email {{CONTACT_EMAIL}} and we will process the request. 

### 4. Retention

Chat history is kept until you ask us to delete it or it is trimmed by the limits above. A saved portfolio and saved funds are kept until you delete them or ask us to. Usage records are kept for operating the service. We have not yet set an automatic expiry for usage records; this is a known gap.

### 5. Security

Broker tokens are encrypted before storage. Access to your data is limited to your own user ID, and every protected request needs a valid sign-in token. No system is perfectly secure. If a breach affects you, we will notify you and the regulator as the law requires.

### 6. Children

InvestEdge is not for people under 18. We do not knowingly collect their data.

### 7. Grievances and changes

Grievance officer: {{GRIEVANCE_OFFICER}}, {{CONTACT_EMAIL}}. If we cannot resolve your complaint you may approach the Data Protection Board of India.

We will update the date below when this notice changes.

Last updated: {{LEGAL_DATE}}
