# maet

Walk to school, dodge the PM2.5. A demo web page for Bangkok students: pick where you are going, and maet shows walking routes coloured by live PM2.5, recommends the one with the least dust, and warns you when dust on the way is above your own warning level.

Made for the Elemental hackathon (team air-08).

## What it does

- **Live PM2.5**: the latest hourly reading from every Air4Thai station (Pollution Control Department) near your trip. Between stations the app estimates the value from stations within 10 km, weighted by distance.
- **Walking routes**: up to 3 walking routes from OpenStreetMap. Each route is coloured by PM2.5 along the way (Thai PCD colour scale).
- **Least-dust route**: dust you breathe = average PM2.5 on the route × walking time. maet recommends the least-dust route only when it saves at least 3%; otherwise it recommends the fastest.
- **Risk warning on screen**: shows when the highest point on the route is above your warning level (everyone 37.5, sensitive 25, or your own number), with advice per level.
- **Notification before leaving home**: set a time and a saved trip; maet checks live data at that time and sends a notification. There's also a "test now" button for the stage.
- Thai / English toggle. Start = your GPS location, or type a place.

## Run it

It needs a small local web server (GPS, notifications and map tiles do not work from a `file://` page):

```bash
python3 -m http.server 5173
```

Then open http://localhost:5173

To use it on a phone, it has to be on an `https://` address (for example GitHub Pages, Vercel or Netlify).

## Limits (say these honestly in the demo)

- Stations are 1–5 km apart, so routes in the same area often differ by only a few percent. On high-dust days the gap between areas is bigger.
- Values between stations are estimates, not street-level measurements.
- The Thai PCD colour scale is defined for 24-hour averages; maet applies it to hourly values as a guide.
- Notifications only fire while the page is open (computer, or Chrome on Android). iPhone is not supported in this demo.

## Data and services

- PM2.5: [Air4Thai](https://air4thai.pcd.go.th), Pollution Control Department
- Walking routes: OSRM foot profile by FOSSGIS (routing.openstreetmap.de)
- Place search: Photon (komoot), Nominatim
- Map: © OpenStreetMap contributors, Leaflet
