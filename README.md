# Green space dashboard

How much green space is within a 10-minute walk of your MRT station? Pick any of Singapore's 149 MRT stations, whether near home, near work or somewhere you've never been. The dashboard shows the parks and nature areas within 800 m of the station on a map, and compares the station with every other station on a dot chart.

It is built for anyone who wants a quick, concrete answer to "how green is the area around this station?" without having to piece together NParks and URA map layers themselves.

**[View the dashboard](https://isoryan.github.io/green-space-dashboard/)**

![Screenshot of the green space dashboard in dark mode, with Bishan selected](docs/screenshot.png)

## Why this question

The Singapore Green Plan 2030 aims for every household to be within a 10-minute walk of a park. That target is about homes, but most people's days also start and end at an MRT station. This dashboard asks the same question from the station's side: once you step out of the gantry, how much park and nature land is within easy walking distance? The answer varies widely, from more than half the area around Hume to none at all around the Tuas stations.

## How to use

- **Find a station** by typing its name in the search box (arrow keys and Enter also work), by clicking a station dot on the map, or by clicking a dot in the chart below. The map zooms to the station and draws its 800 m circle.
- **Read the map.** Green space inside the circle is shown in a stronger green than green space outside it, so you can see exactly what is being counted.
- **Read the summary panel.** It gives the share of the circle that is green space, how the station ranks against the others ("Greener than 46% of stations"), and the parks that fall partly inside the circle. Long lists are shortened, with a button to show the rest. For a station with no green space in its circle, the panel gives the distance to the nearest green space instead.
- **Read the dot chart.** Each dot is one station, placed by its share of green space. The dashed line marks the median station, and the selected station is highlighted and labelled. Hover over any dot to see its name and figure.
- **Zoom and pan** with the + and − buttons, Ctrl + scroll, or by dragging the map (pinch with two fingers on a phone). *Whole island* returns to the full view, and the × in the search box clears the selection.
- **Switch between dark and light mode** with the button in the top-right corner. The choice is remembered on your next visit.

## How the numbers are calculated

**The 10-minute walk.** Each station gets a circle with a radius of 800 m, about 10 minutes' walk at an average pace. The circle is a straight-line distance, not a walking route. Coastal stations get the same circle as every other station, even where part of it falls over the sea, so that all stations are measured the same way.

**The station's centre point.** URA's rail station layer gives each station as one or more outlines. Interchanges and stations with several outlines are merged into one, and the circle is centred on the middle of the merged outline.

**Green space** is the combined area of two sources, with any overlap counted once:

1. NParks' parks and nature reserves.
2. Land zoned *Park* in URA's Master Plan 2025 (2025 Amendment). This picks up places such as Gardens by the Bay, which NParks does not manage and which would otherwise score 0%. Five zones that are not usable park land were removed after a manual check (see below). Other zones, such as *Open Space* and *Beach Area*, are not counted.

**Share of green space** is the green area inside the circle divided by the circle's area (about 201 ha).

**Ranking.** "Greener than X% of stations" is the share of the other 148 stations with a strictly lower figure, rounded down so that it is never overstated. Stations tied at 0% are described as tied for the lowest score.

**Parks listed in the panel** are those with at least 0.1 ha inside the circle, largest first. Park names are tidied from NParks' abbreviated source names (for example, "MACRITCHIE RESERVOIR PK" becomes "MacRitchie Reservoir Park"), and parks stored in several parts are merged into one name (for example, East Coast Park's Areas A to H). URA's zones have no names, so zoned park land is listed as "other land zoned as park", except for a few large zones named by hand: Gardens by the Bay, Old Holland Field, and land belonging to Bedok Reservoir Park and Bukit Batok Nature Park.

**Nearest green space.** For the seven stations at 0%, the panel gives the straight-line distance from the station's centre point to the edge of the nearest green space.

**Precision.** All areas and distances are calculated in Singapore's own map projection (SVY21), in metres, using the full-detail shapes. The shapes on the map are simplified to about 1 m so that the page loads quickly, but this does not affect the figures.

## Checking the zoned park land

Land zoned *Park* is not always a park yet: some of it is undeveloped forest or land set aside for the future. To catch this, the build script lists every patch of zoned park land that lies outside NParks land and puts at least 1 ha inside a station's circle (128 patches in all), with a Google Maps link for each.

I checked the 14 largest patches (at least 5 ha inside a circle) and a few others by hand, station by station: I selected the station on the dashboard, circled doubtful areas on a screenshot of the map, then looked at each patch on Google Maps for satellite imagery, park names and footpaths. The rule I used:

- **Keep** land you can walk into, or land continuous with a park's grounds.
- **Exclude** stand-alone land with no paths, especially land cut off from the nearest park by a road.
- Decide on whole patches only, and when unsure, lean towards excluding.

Five patches were excluded: undeveloped forest north of Bukit Batok, land next to Bukit Gombak camp, two areas of inaccessible forest near Springleaf, and land near Hume that has no paths and is separated from Bukit Batok Nature Park by Lorong Sesuai. A few cases worth noting:

- Bukit Gombak camp is zoned *Special Use*, not *Park*, so it was never counted.
- Bukit Batok Town Park (Little Guilin) and the Central Catchment Nature Reserve are NParks land, so they stay counted whatever the zoning check finds.
- One excluded patch falls inside both the Bukit Batok and Bukit Gombak circles, so excluding it lowered both stations' figures.
- At Hume, I first leaned towards keeping the patch beside Bukit Batok Nature Park, then excluded it for consistency with similar land at Springleaf.
- Thin roadside slivers near Bukit Gombak (under 1 ha in total) were left as they are.

## Key design decisions

- **One question as the title.** The dashboard is framed around a single question, and the subtitle invites readers to try any station, not only their own.
- **A map and a dot chart as the main visuals.** The map answers "what is near this station?", showing the actual parks; the dot chart answers "is that a lot?", placing the station among all 149. Together they give both the detail and the context.
- **Only the green space inside the circle is highlighted.** Green space just outside the circle stays visible in a softer shade, so readers can see what is being counted and what narrowly misses out.
- **A dot chart rather than a ranked bar chart.** With 149 stations, a bar chart would be too long to read. A dot chart shows the whole spread at once: most stations bunch below 10%, with a long tail of greener ones. The median line gives a reference point, and only the clear outlier, Hume, is labelled permanently, to avoid clutter.
- **Search instead of a dropdown.** A dropdown of 149 stations is slow to scroll, so stations are found by typing. Selecting one zooms the map to it; hovering over a station shows only its name.
- **A whole-island view to start.** No station is preselected, so first-time readers see the overall picture and choose for themselves. The page's notes are kept short; the reasoning behind the figures lives in this README.
- **Signature style shared with the CPI dashboard.** The page uses the same structure (question title, subtitle, controls, main visual, footer with notes and sources), the same fonts (Gelasio and Inter) and the same dark/light toggle as my [CPI dashboard](https://isoryan.github.io/CPI-dashboard/), so the two read as a set.
- **No network requests.** The data, the fonts and the D3 charting library are all stored in the repository, and the page loads nothing from other sites. It works offline when opened from a local copy.

## Verification

- **Reference values.** After adding URA's zoned park land, the build's results were compared with expected figures worked out beforehand: the median (4.8%), the number of stations at 0% (7) and under 2% (30), and the figures for seven test stations (Gardens by the Bay, Bayfront, Marina Bay, Hume, Bukit Gombak, Springleaf and Bukit Batok). All matched to within 0.1 percentage points.
- **Data checks.** The build script stops with an error if any station on the exclusion list is missing from URA's data (so a renamed station can't slip through), if the list doesn't hold exactly 44 unique names, if two stations end up with the same display name, or if a zone is both excluded and named.
- **Circle accuracy.** Each circle is drawn with 128 sides. Its area (200.98 ha) is within 0.1 ha of a true circle's (201.06 ha).
- **Page tests.** A test script opened the page at desktop and phone widths in both themes, selected stations by search, by map click and by dot-chart click, and checked the panel, zoom and highlights after each step. It also confirmed that the page logged no errors and made no requests beyond its own files.
- **Manual checks.** The zoned park land was checked by hand, as described above. Station names and park names were reviewed in the build report, and edge cases such as Fort Canning (listed in URA's data under its old working name, River Valley) were fixed.

## Data

- **Sources** (all via data.gov.sg, accessed on 2 December 2026):
  - [NParks Parks and Nature Reserves](https://data.gov.sg/datasets/d_77d7ec97be83d44f61b85454f844382f/view), NParks
  - [Amendment to Master Plan 2025 Rail Station Layer](https://data.gov.sg/datasets/d_6f5107a8cf6c9a32439cffbfa9013423/view), URA
  - [Amendment to Master Plan 2025 Land Use Layer](https://data.gov.sg/datasets/d_7a03324bed531cdff76a16239b0e84e1/view), URA: *Park* zones only
  - [Master Plan 2025 Planning Area Boundary (No Sea)](https://data.gov.sg/datasets/d_2cc750190544007400b2cfd5d7f53209/view), URA: used for the base map only
- **Stations included:** MRT stations that are open, or opening on 26 December 2026 (Bedok South, Sungei Bedok and Xilin): 149 in total. LRT stations and 44 future MRT stations listed in URA's layer are left out.
- **Licence:** [Singapore Open Data Licence version 1.0](https://data.gov.sg/open-data-licence). The fonts Gelasio and Inter are used under the SIL Open Font License, and D3 under the ISC licence; the licence files are in `fonts/` and `lib/`.

## Limitations

- **Straight lines, not walking routes.** The 800 m circle ignores roads, rivers, fences and expressways. Some green space inside a circle may take much longer than 10 minutes to reach on foot, and the circle covers more ground than a real 10-minute walk would.
- **A different "10-minute walk" from the government's.** Singapore's park-access target measures a 10-minute walk as 400 m, which allows for indirect routes. This dashboard uses 800 m, a straight-line distance, so its figures are not comparable with official ones.
- **Area, not quality.** A hectare of nature reserve counts the same as a hectare of lawn or a small playground. The figure says how much green space is nearby, not how pleasant or usable it is.
- **What isn't counted.** Street trees, estate gardens, private green space, and green land zoned for other uses (such as *Open Space* or military land) are left out, even where they make an area feel green.
- **Coastal stations score lower.** Where part of a circle is sea, that part can't hold green space, so coastal stations' figures are lower than their surroundings might suggest. This was kept for consistency.
- **Station locations are indicative.** URA's layer gives station outlines from the Master Plan, and the circle is centred on the middle of each outline, not on a specific exit.
- **Updates are manual.** The dashboard reflects the data at its last refresh. New stations, parks and zoning changes appear only after the data is rebuilt.

## Updating the data

1. Download the latest GeoJSON for each of the four datasets above and save it in `data/raw/` under the same file name, replacing the old file. The full land use file is about 190 MB, too big for GitHub, so it is git-ignored; the build saves a small extract of its *Park* zones, which is committed instead.
2. In `scripts/build_data.py`, update `ACCESSED_DATE`, and remove any stations that have since opened from `EXCLUDED_STATIONS`.
3. Set up the environment once (Windows commands shown):
   ```
   python -m venv .venv
   .venv\Scripts\python -m pip install -r requirements.txt
   ```
4. Run `.venv\Scripts\python scripts\build_data.py`. The script checks the station list, recalculates every station, rewrites the files in `data/processed/`, and writes a list of zoned park patches to check in `_working/ura_park_check.txt`.
5. Check any new patches in that list, add any that aren't real parks yet to `EXCLUDED_URA_PARKS` in the script, and run it again.
6. Update the "accessed on" date in the footer of `index.html`, then open `index.html` in a browser to check the result. No web server or build step is needed.

## AI assistance

This dashboard was built with AI tools:

- **Claude (chat)** helped me choose the data sources, plan the design, draft the prompts for the coding agent, and review each set of changes. During the manual check of zoned park land, it matched the areas I circled on screenshots to the patches in URA's data.
- **Claude Code** wrote the code: the data preparation script, the dashboard itself and the page tests.
- I set the requirements (including the question, the definition of green space, and which stations to include), chose the design, carried out the manual check of zoned park land, and tested the result.

## Author

Ryan Tan · ryantan5577@gmail.com
