# Exchange holiday calendars

Import one CSV per market on **Markets → Holiday calendar** (or `POST /api/holidays/{market}/import`).

```
date,description
2027-01-01,New Year's Day
```

Take dates from the exchange's official notice (NEPSE / SEBON circulars, NSE/BSE holiday
lists, NYSE/Nasdaq holiday calendars). They change every year, so none are bundled here.
