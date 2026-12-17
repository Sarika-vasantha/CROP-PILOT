# AgriGrain full-stack website starter

A working local full-stack prototype for the combined crop-planning + farmer-to-buyer marketplace project.

## Features
- Role-based registration and login: Farmer, Buyer, Dealer/Service Provider
- Password hashing and session-based authentication
- Farmer farm profile (acreage, soil, water, season)
- Crop planner with transparent demo scoring rules
- Market insights page (clearly marked illustrative sample prices)
- Farmer produce listings and listing closure
- Buyer/dealer browsing and inquiry submission
- Farmer inquiry inbox
- Dealer facility/service listings (storage, processing, collection)
- SQLite database created automatically

## Run locally
Requires Python 3.10+.

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5000

The SQLite database `agrigrain.db` is created on first run.

## Demo flow
1. Register a Farmer account and add farm details.
2. Use Crop Planner to compare crop options.
3. Publish produce from "Add produce listing".
4. Open a private/incognito browser and register as Buyer.
5. Send an inquiry to a farmer listing.
6. Log back in as Farmer and open the inquiry inbox.
7. Register as Dealer to publish storage/processing services.

## Important before public deployment
This is a student-project starter, not a production-ready commercial platform.
- Change `SECRET_KEY` to a long random secret using an environment variable.
- Turn off Flask debug mode and deploy behind HTTPS.
- Add CSRF protection, rate limiting, email/phone verification, password reset and audit logs.
- Validate and moderate listings; add dispute handling, payment and delivery workflows only with appropriate safeguards.
- Connect verified local soil/weather/market data sources. Current crop scoring and displayed prices are demonstration examples, not agronomic or financial guarantees.
- Replace the demo crop scoring with locally validated agronomist-reviewed rules or a trained model. Show prediction confidence and limitations.
- Add privacy notices, consent and data-retention controls before collecting real farmer data.
