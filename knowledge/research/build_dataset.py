"""Build the Anemo air quality & health relationships dataset (>=1000 rows)."""
import itertools, csv
import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

OUT = "/mnt/project-files/research/"

# ---------------------------------------------------------------- sources
S = {
 "WHO_AQG": ("WHO Global Air Quality Guidelines 2021", "https://www.who.int/publications/i/item/9789240034228"),
 "WHO_FS": ("WHO fact sheet: Ambient (outdoor) air pollution and health", "https://www.who.int/news-room/fact-sheets/detail/ambient-(outdoor)-air-quality-and-health"),
 "WHO_HH": ("WHO fact sheet: Household air pollution", "https://www.who.int/news-room/fact-sheets/detail/household-air-pollution-and-health"),
 "EPA_PM": ("US EPA Integrated Science Assessment for Particulate Matter (2019, + 2022 supplement)", "https://www.epa.gov/isa/integrated-science-assessment-isa-particulate-matter"),
 "EPA_O3": ("US EPA Integrated Science Assessment for Ozone (2020)", "https://www.epa.gov/isa/integrated-science-assessment-isa-ozone-and-related-photochemical-oxidants"),
 "EPA_NO2": ("US EPA Integrated Science Assessment for Oxides of Nitrogen (2016)", "https://www.epa.gov/isa/integrated-science-assessment-isa-oxides-nitrogen-health-criteria"),
 "EPA_SO2": ("US EPA Integrated Science Assessment for Sulfur Oxides (2017)", "https://www.epa.gov/isa/integrated-science-assessment-isa-sulfur-oxides-health-criteria"),
 "EPA_CO": ("US EPA Integrated Science Assessment for Carbon Monoxide (2010)", "https://www.epa.gov/isa/integrated-science-assessment-isa-carbon-monoxide"),
 "AIRNOW": ("AirNow (US EPA): AQI basics and sensitive groups", "https://www.airnow.gov/aqi/aqi-basics/"),
 "AIRNOW_SMOKE": ("AirNow / US EPA Wildfire Smoke Guide", "https://www.airnow.gov/wildfire-smoke-guide-publications/"),
 "EPA_IAQ": ("US EPA Indoor Air Quality", "https://www.epa.gov/indoor-air-quality-iaq"),
 "EPA_CLEANER": ("US EPA Guide to Air Cleaners in the Home", "https://www.epa.gov/indoor-air-quality-iaq/guide-air-cleaners-home"),
 "IARC": ("IARC (WHO) 2013: Outdoor air pollution classified as carcinogenic to humans (Group 1)", "https://www.iarc.who.int/wp-content/uploads/2018/07/pr221_E.pdf"),
 "IARC_DIESEL": ("IARC (WHO) 2012: Diesel engine exhaust carcinogenic (Group 1)", "https://www.iarc.who.int/wp-content/uploads/2018/07/pr213_E.pdf"),
 "GBD": ("GBD 2019 Risk Factors Collaborators, The Lancet 2020", "https://doi.org/10.1016/S0140-6736(20)30752-2"),
 "CHEN_HOEK": ("Chen & Hoek 2020, Environment International (long-term PM & mortality meta-analysis for WHO AQG)", "https://doi.org/10.1016/j.envint.2020.105974"),
 "ORELLANO": ("Orellano et al. 2020, Environment International (short-term exposure & mortality meta-analysis for WHO AQG)", "https://doi.org/10.1016/j.envint.2020.106010"),
 "TH_AQI": ("Thai Government / Pollution Control Department: AQI criteria update (effective 1 June 2023)", "https://www.thailand.go.th/event-detail/001_04_073"),
 "AIR4THAI": ("Thai PCD Air4Thai real-time monitoring", "http://air4thai.pcd.go.th/"),
 "AQLI": ("AQLI (Univ. of Chicago) Thailand Fact Sheet 2025", "https://aqli.epic.uchicago.edu/files/Thailand%20FactSheet_2025_FINAL.pdf"),
 "MUELLER": ("Mueller et al. 2020, Environmental Health 19:77 (northern Thailand PM & hospital visits)", "https://pmc.ncbi.nlm.nih.gov/articles/PMC7333306"),
 "NASA_TH": ("NASA/GISTDA ASIA-AQ Thailand rapid science synthesis report", "https://espo.nasa.gov/sites/default/files/documents/2026-07/ASIA_AQ_RSSR_Thailand_EN%20_final.pdf"),
 "EPA_HEAT": ("US EPA: Climate change and air quality (heat, ozone, wildfire)", "https://www.epa.gov/air-research/air-quality-and-climate-change-research"),
 "EPA_GHG": ("US EPA: Overview of greenhouse gases", "https://www.epa.gov/ghgemissions/overview-greenhouse-gases"),
}

def src(keys):
    return "; ".join(S[k][0] for k in keys), " ; ".join(S[k][1] for k in keys)

rows = []
def add(**kw):
    rows.append(kw)

# ================================================================ PART A: DRIVERS OF AIR QUALITY
# (category, factor, pollutants, direction, simple explanation, strength, thai_rel, thai_note, sources)
D = [
 # --- Sources: burning
 ("Source - burning","Open burning of crop residue (rice straw, corn stalks)",["PM2.5","PM10","CO","Black carbon","O3 (downwind)","CO2"],"Increases","Burning fields releases smoke full of tiny particles and gases.","Strong","High","Main dry-season source in North, Northeast and Central Thailand.",["NASA_TH","WHO_FS"]),
 ("Source - burning","Sugarcane pre-harvest burning",["PM2.5","PM10","CO","Black carbon"],"Increases","Farmers burn cane leaves before cutting; smoke drifts to nearby towns.","Strong","High","Harvest season roughly Dec-Apr in Central/Northeast.",["NASA_TH","AIR4THAI"]),
 ("Source - burning","Forest fires",["PM2.5","PM10","CO","Black carbon","O3 (downwind)","CO2"],"Increases","Burning forests give off huge amounts of smoke.","Strong","High","Forests had ~75% of hotspots in March 2024 (NASA/GISTDA).",["NASA_TH","AIRNOW_SMOKE"]),
 ("Source - burning","Transboundary smoke from Myanmar and Laos",["PM2.5","PM10","CO","O3 (downwind)"],"Increases","Wind carries smoke across borders, so Thai air gets dirty even without local fires.","Strong","High","Hotspots in Myanmar/Laos often outnumber Thai ones; westerly winds push smoke into the North.",["NASA_TH"]),
 ("Source - burning","Indonesian peat/forest fire haze",["PM2.5","PM10","CO"],"Increases","Big fires in Sumatra/Borneo can send haze to southern Thailand.","Moderate","Medium","Mainly affects the South in some dry years.",["WHO_FS","AIR4THAI"]),
 ("Source - burning","Household waste burning",["PM2.5","PM10","CO","Dioxins/toxics"],"Increases","Burning trash makes smoke plus toxic chemicals from plastic.","Moderate","Medium","Common in villages and small towns.",["WHO_FS","EPA_IAQ"]),
 ("Source - burning","Charcoal grilling and street food cooking",["PM2.5","CO","Black carbon"],"Increases","Charcoal and grilling make smoke near where people stand.","Moderate","Medium","Very common at roadside food stalls.",["WHO_HH"]),
 ("Source - burning","Incense and joss paper burning",["PM2.5","CO","VOCs"],"Increases","Incense smoke contains fine particles, especially indoors.","Moderate","Medium","Common at temples, shrines and homes; peaks at festivals.",["EPA_IAQ","WHO_HH"]),
 ("Source - burning","Mosquito coils",["PM2.5","CO"],"Increases","Burning coils releases fine particles into a closed room.","Moderate","Medium","Widely used in Thai homes.",["EPA_IAQ"]),
 ("Source - burning","Tobacco smoking (incl. second-hand smoke)",["PM2.5","CO","VOCs"],"Increases","Cigarette smoke is one of the biggest indoor PM sources.","Strong","Medium","Second-hand smoke at home affects children.",["EPA_IAQ","WHO_HH"]),
 ("Source - burning","Solid-fuel cooking (wood/charcoal) indoors",["PM2.5","CO","Black carbon"],"Increases","Burning wood or charcoal inside fills the home with smoke.","Strong","Medium","Still used in some rural homes.",["WHO_HH"]),
 ("Source - burning","Fireworks and lanterns (festivals)",["PM2.5","PM10","SO2"],"Increases","Fireworks release smoke and metal particles for a few hours.","Moderate","Low","Short spikes on New Year, Loy Krathong.",["WHO_FS"]),
 # --- Sources: transport
 ("Source - transport","Diesel trucks and buses",["PM2.5","NO2","Black carbon","CO2"],"Increases","Diesel engines make soot and nitrogen oxides.","Strong","High","Large contributor to Bangkok PM2.5 in the dry season.",["IARC_DIESEL","NASA_TH"]),
 ("Source - transport","Old vehicles without modern emission standards",["PM2.5","NO2","CO","VOCs"],"Increases","Older engines and filters burn fuel less cleanly.","Strong","High","Thailand is moving to Euro 5/6 fuel and engine standards.",["WHO_FS","AIR4THAI"]),
 ("Source - transport","Traffic congestion / idling",["PM2.5","NO2","CO","VOCs","CO2"],"Increases","Stop-and-go traffic burns more fuel per km.","Strong","High","Bangkok rush hours.",["EPA_NO2","WHO_FS"]),
 ("Source - transport","Motorcycles (two-stroke and poorly tuned)",["PM2.5","CO","VOCs"],"Increases","Small engines can be very dirty per km if old or untuned.","Moderate","High","Motorcycles are the most common vehicle in Thailand.",["WHO_FS"]),
 ("Source - transport","Road dust from traffic",["PM10","PM2.5"],"Increases","Tyres and wind lift dust from roads.","Moderate","Medium","Worse on dry, unpaved or construction-site roads.",["EPA_PM"]),
 ("Source - transport","Tyre and brake wear",["PM10","PM2.5"],"Increases","Brakes and tyres wear into tiny particles, even on electric cars.","Moderate","Medium","Grows with traffic volume.",["EPA_PM"]),
 ("Source - transport","Shipping and port activity",["PM2.5","SO2","NO2"],"Increases","Ships burn heavy fuel with sulfur.","Moderate","Medium","Laem Chabang, Bangkok port, Map Ta Phut.",["EPA_SO2"]),
 ("Source - transport","Airports and aircraft",["NO2","PM2.5 (ultrafine)"],"Increases","Jet engines release NOx and ultrafine particles near airports.","Limited","Low","Suvarnabhumi, Don Mueang areas.",["EPA_NO2"]),
 ("Source - transport","Switch to electric vehicles / mass transit",["PM2.5","NO2","CO","CO2"],"Decreases","Fewer tailpipes means less exhaust where people breathe.","Moderate","Medium","BTS/MRT expansion; EV growth in Bangkok.",["WHO_FS","EPA_GHG"]),
 # --- Sources: industry & energy
 ("Source - industry","Coal and lignite power plants",["SO2","PM2.5","NO2","CO2","Mercury"],"Increases","Burning coal releases sulfur, particles and CO2.","Strong","Medium","Mae Moh (Lampang) lignite plant has a history of SO2 events.",["EPA_SO2","WHO_FS"]),
 ("Source - industry","Petrochemical and refinery plants",["VOCs","SO2","NO2","O3 (downwind)","PM2.5"],"Increases","Factories leak VOCs and burn fuel, which form ozone and particles.","Strong","Medium","Map Ta Phut / Rayong (EEC).",["EPA_O3","EPA_SO2"]),
 ("Source - industry","Factory boilers and industrial fuel combustion",["PM2.5","SO2","NO2","CO2"],"Increases","Burning fuel for heat or steam releases pollutants from chimneys.","Strong","Medium","Industrial estates around Bangkok, Samut Prakan, Chonburi.",["WHO_FS"]),
 ("Source - industry","Cement, quarrying and stone crushing",["PM10","PM2.5"],"Increases","Crushing rock and making cement throws dust into the air.","Strong","Medium","Saraburi province is a known hotspot for dust.",["EPA_PM","AIR4THAI"]),
 ("Source - industry","Construction sites",["PM10","PM2.5"],"Increases","Digging, cutting and trucks create dust.","Moderate","High","Constant building in Bangkok.",["EPA_PM"]),
 ("Source - industry","Sugar mills and biomass boilers",["PM2.5","PM10"],"Increases","Burning bagasse or biomass for energy makes smoke.","Moderate","Medium","Sugar regions in Northeast/Central.",["WHO_FS"]),
 ("Source - industry","Agricultural fertiliser and livestock ammonia",["PM2.5 (secondary)"],"Increases","Ammonia reacts with other gases to form new particles in the air.","Moderate","Medium","Contributes to secondary PM in farm areas.",["EPA_PM"]),
 ("Source - industry","Solvents, paints and fuel evaporation",["VOCs","O3 (downwind)"],"Increases","Evaporating chemicals help create ozone in sunlight.","Moderate","Medium","Aromatic VOCs matter most in Bangkok (NASA/GISTDA).",["NASA_TH","EPA_O3"]),
 ("Source - industry","Stricter emission rules and enforcement",["PM2.5","SO2","NO2"],"Decreases","Filters and scrubbers on chimneys remove pollution before release.","Strong","Medium","Depends on Thai enforcement.",["WHO_AQG"]),
 # --- Secondary chemistry
 ("Chemistry","Sunlight + NOx + VOCs (photochemistry)",["O3","PM2.5 (secondary)"],"Increases","Sunlight 'cooks' gases into ozone and new particles.","Strong","High","Ozone peaks mid-afternoon; Bangkok up to ~20 ppb/hr production.",["NASA_TH","EPA_O3"]),
 ("Chemistry","Gas-to-particle conversion (SO2/NOx to sulfate/nitrate)",["PM2.5 (secondary)"],"Increases","Gases turn into tiny salt particles while floating in the air.","Strong","High","Sulfate and nitrate pooled near the surface in Bangkok.",["NASA_TH","EPA_PM"]),
 ("Chemistry","Aging of smoke during transport",["PM2.5 (secondary)","O3"],"Increases","Smoke keeps reacting and can form more particles and ozone downwind.","Moderate","High","Smoke from the North/neighbours ages on its way to Bangkok.",["NASA_TH"]),
 ("Chemistry","Natural VOCs from trees (isoprene)",["O3"],"Increases","Trees give off isoprene, which can help ozone form when NOx is present.","Moderate","Medium","~20% of ozone-forming VOC reactivity in Thailand (NASA/GISTDA).",["NASA_TH"]),
 ("Chemistry","High humidity",["PM2.5 (secondary)"],"Increases","Moist air helps some gases turn into particles and particles swell.","Moderate","High","Tropical conditions favour secondary PM.",["NASA_TH"]),
 # --- Weather / meteorology
 ("Weather","Low wind speed / calm air",["PM2.5","PM10","NO2","CO","O3"],"Increases","Without wind, pollution is not blown away and builds up.","Strong","High","Calm days in Dec-Feb make Bangkok PM2.5 spike.",["NASA_TH","WHO_FS"]),
 ("Weather","Strong wind",["PM2.5","NO2","CO"],"Decreases","Wind spreads and dilutes pollution.","Strong","High","Monsoon surges clear Bangkok air.",["NASA_TH"]),
 ("Weather","Strong wind over dry land",["PM10"],"Increases","Wind can lift dust from dry soil.","Moderate","Low","Mostly dry season, open land.",["EPA_PM"]),
 ("Weather","Temperature inversion",["PM2.5","PM10","NO2","CO"],"Increases","A warm air 'lid' traps cool, dirty air near the ground.","Strong","High","Common on cool dry-season mornings.",["NASA_TH","WHO_FS"]),
 ("Weather","Shallow mixing layer (boundary layer)",["PM2.5","PM10","NO2","CO"],"Increases","Pollution has less space to spread upwards.","Strong","High","Shallow stable layers trap pollution (NASA/GISTDA).",["NASA_TH"]),
 ("Weather","Rain (wet deposition)",["PM2.5","PM10","SO2"],"Decreases","Rain washes particles out of the air.","Strong","High","Rainy season (May-Oct) has the cleanest air.",["NASA_TH"]),
 ("Weather","Long dry spell",["PM2.5","PM10"],"Increases","No rain means particles stay in the air and fires spread more easily.","Strong","High","Dry season Nov-Apr.",["NASA_TH"]),
 ("Weather","Hot sunny weather",["O3"],"Increases","More sunlight and heat speed up ozone formation.","Strong","High","Ozone above 70 ppb mainly Feb-Apr in Chiang Mai.",["NASA_TH","EPA_HEAT"]),
 ("Weather","Cool season high pressure (northeast monsoon onset)",["PM2.5"],"Increases","Stable high pressure air keeps pollution close to the ground.","Strong","High","Bangkok PM2.5 peaks Jan-Feb (~40 µg/m³ avg).",["NASA_TH"]),
 ("Weather","Northeast monsoon surge (strong cold push)",["PM2.5","NO2"],"Decreases","A strong surge brings wind and sometimes rain, cleaning the air.","Moderate","High","Seen 19-20 March 2024 (NASA/GISTDA).",["NASA_TH"]),
 ("Weather","Southwest monsoon (rainy season)",["PM2.5","PM10"],"Decreases","Steady wind and rain keep air cleaner.","Strong","High","May-Oct Bangkok average ~12 µg/m³.",["NASA_TH"]),
 ("Weather","Sea breeze / onshore wind",["NO2","O3","PM2.5"],"Changes location","Sea breeze pushes city pollution inland.","Moderate","Medium","Southerly winds moved Bangkok NO2 north (NASA/GISTDA).",["NASA_TH"]),
 ("Weather","Heatwaves",["O3","PM2.5"],"Increases","Heat speeds chemistry and often comes with stagnant air.","Moderate","Medium","Hot season Mar-May.",["EPA_HEAT"]),
 ("Weather","Wind direction from burning areas",["PM2.5","CO"],"Increases","If the wind blows from fire zones, smoke arrives.","Strong","High","Westerlies bring smoke from upper Indochina.",["NASA_TH"]),
 # --- Geography
 ("Geography","Valley / basin terrain",["PM2.5","PM10","O3","CO"],"Increases","Mountains around a valley stop pollution from escaping.","Strong","High","Chiang Mai sits in a valley that traps smoke.",["NASA_TH"]),
 ("Geography","Night-time downslope (mountain) winds",["PM2.5","CO"],"Increases","Cool air sinks at night and can carry forest smoke into towns.","Moderate","High","Observed in Chiang Mai.",["NASA_TH"]),
 ("Geography","Living near busy roads (<200 m)",["NO2","PM2.5 (ultrafine)","Black carbon","CO"],"Increases","Traffic pollution is highest right next to roads.","Strong","High","Bangkok, big city streets.",["EPA_NO2"]),
 ("Geography","Street canyons (tall buildings on both sides)",["NO2","PM2.5","CO"],"Increases","Buildings block wind so exhaust stays in the street.","Moderate","High","Central Bangkok.",["EPA_NO2"]),
 ("Geography","Living near industrial estates",["SO2","VOCs","PM2.5","NO2"],"Increases","Chimneys and leaks are close by.","Strong","Medium","Rayong, Samut Prakan, Saraburi.",["EPA_SO2"]),
 ("Geography","Coastal location",["PM2.5"],"Decreases","Sea air often dilutes pollution.","Moderate","Medium","Coastal sites had lower ozone than north Bangkok (NASA/GISTDA).",["NASA_TH"]),
 ("Geography","Distance from city centre (downwind suburbs)",["O3"],"Increases","Ozone forms while air travels, so downwind suburbs can have more ozone.","Moderate","Medium","Ozone >100 ppb north of Bangkok vs ~40 ppb near coast.",["NASA_TH","EPA_O3"]),
 ("Geography","Urban green space / trees",["PM2.5","PM10"],"Decreases","Leaves catch some particles and parks are farther from traffic.","Limited","Medium","Effect is small; mostly helps by distance from roads.",["WHO_FS"]),
 ("Geography","Altitude / hilltop location",["PM2.5"],"Decreases","Hilltops can be above the trapped valley layer (but smoke can be injected higher).","Limited","Medium","Doi Suthep vs Chiang Mai city.",["NASA_TH"]),
 # --- Time
 ("Time","Morning rush hour (07-09)",["NO2","CO","PM2.5"],"Increases","Lots of cars plus a shallow morning air layer.","Strong","High","Bangkok traffic peaks.",["EPA_NO2","NASA_TH"]),
 ("Time","Evening rush hour (17-20)",["NO2","CO","PM2.5"],"Increases","Traffic increases and the air layer shrinks after sunset.","Strong","High","Bangkok traffic peaks.",["EPA_NO2"]),
 ("Time","Mid-afternoon (12-16)",["O3"],"Increases","Ozone peaks when the sun is strongest.","Strong","High","Measured mid-afternoon peaks in Thailand.",["NASA_TH","EPA_O3"]),
 ("Time","Mid-afternoon (12-16)",["PM2.5"],"Decreases","The air layer grows tall at midday so particles spread out.","Moderate","High","Daytime mixing usually lowers PM2.5.",["NASA_TH"]),
 ("Time","Night and early morning",["PM2.5","PM10","CO"],"Increases","A shallow night layer traps smoke and exhaust.","Strong","High","Burning often happens late afternoon/evening; smoke settles overnight.",["NASA_TH"]),
 ("Time","Weekdays vs weekends",["NO2","CO"],"Increases","More commuting and trucks on weekdays.","Moderate","Medium","City traffic patterns.",["EPA_NO2"]),
 ("Time","Dry season (Nov-Apr)",["PM2.5","PM10"],"Increases","No rain, calm air, and burning season all at once.","Strong","High","Bangkok Nov-Apr averages exceed 15 µg/m³.",["NASA_TH"]),
 ("Time","Rainy season (May-Oct)",["PM2.5","PM10"],"Decreases","Rain and wind clean the air.","Strong","High","Bangkok May-Oct ~12 µg/m³.",["NASA_TH"]),
 ("Time","Burning season in the North (Feb-Apr)",["PM2.5","PM10","CO","O3"],"Increases","Peak fire months in the North and neighbouring countries.","Strong","High","Northern provinces lose ~2.7 years of life expectancy (AQLI).",["NASA_TH","AQLI"]),
 ("Time","Long holidays (e.g., Songkran) with fewer commuters",["NO2","CO"],"Decreases","Fewer cars in the city.","Limited","Medium","Bangkok empties during holidays.",["EPA_NO2"]),
 # --- Indoor / outdoor
 ("Indoor/outdoor","Closed windows, sealed building",["PM2.5 (from outside)"],"Decreases","Less outside air gets in, so smoke stays outside.","Moderate","High","Useful on bad-air days.",["AIRNOW_SMOKE","EPA_IAQ"]),
 ("Indoor/outdoor","Closed windows with indoor sources (cooking, incense)",["PM2.5","CO","CO2"],"Increases","Indoor pollution has nowhere to go.","Moderate","High","Balance: close windows on bad days but ventilate after cooking.",["EPA_IAQ"]),
 ("Indoor/outdoor","Open-air buildings and classrooms",["PM2.5 (indoor)"],"Increases","Indoor levels become almost the same as outdoors.","Strong","High","Many Thai schools have open windows and fans.",["AIRNOW_SMOKE"]),
 ("Indoor/outdoor","HEPA air purifier in room",["PM2.5 (indoor)"],"Decreases","Filters trap fine particles from room air.","Strong","High","Effective if sized right and doors/windows closed.",["EPA_CLEANER"]),
 ("Indoor/outdoor","Air conditioner with good filter (recirculating)",["PM2.5 (indoor)"],"Decreases","Recirculating air through a filter removes some particles.","Moderate","High","Basic AC filters catch mostly larger dust; better filters help more.",["EPA_CLEANER"]),
 ("Indoor/outdoor","Many people in a closed room",["CO2"],"Increases","People breathe out CO2; high CO2 is a sign of poor ventilation.","Strong","Medium","Crowded air-conditioned classrooms.",["EPA_IAQ"]),
 ("Indoor/outdoor","Gas stove without hood",["NO2","CO"],"Increases","Gas burning makes NO2 indoors.","Moderate","Medium","Kitchen ventilation matters.",["EPA_NO2","EPA_IAQ"]),
 ("Indoor/outdoor","Inside a car with outside-air vent open in traffic",["NO2","PM2.5","CO"],"Increases","The car sucks in exhaust from the vehicle in front.","Moderate","High","Use recirculate mode in heavy traffic.",["EPA_NO2"]),
 ("Indoor/outdoor","Mould and damp",["Bioaerosols"],"Increases","Damp homes grow mould that irritates lungs.","Moderate","Medium","Humid climate, rainy season.",["EPA_IAQ"]),
 # --- Policy / land use
 ("Policy","Burning bans and fire-control programmes",["PM2.5","PM10","CO"],"Decreases","Fewer fires means less smoke - if enforced.","Moderate","High","Annual burning bans in northern provinces.",["NASA_TH"]),
 ("Policy","Cross-border (ASEAN) haze agreements",["PM2.5"],"Decreases","Neighbours working together can cut transboundary smoke.","Limited","High","Much smoke is outside Thailand's direct control.",["NASA_TH"]),
 ("Policy","Cleaner fuel standards (low sulfur Euro 5)",["PM2.5","SO2"],"Decreases","Lower-sulfur fuel lets filters work and cuts particles.","Strong","Medium","Thailand shifting to Euro 5 fuel.",["WHO_AQG"]),
 ("Policy","Truck entry limits in city on bad-air days",["PM2.5","NO2"],"Decreases","Fewer heavy diesel vehicles in the city.","Moderate","Medium","Used in Bangkok during PM2.5 episodes.",["AIR4THAI"]),
 ("Policy","Work-from-home on high-PM days",["NO2","PM2.5"],"Decreases","Fewer commuters on the road.","Limited","Medium","Bangkok has asked for WFH on bad days.",["AIR4THAI"]),
 ("Policy","Deforestation and land clearing by fire",["PM2.5","CO2"],"Increases","Clearing land with fire creates smoke and releases stored carbon.","Strong","High","Land conversion for crops in the region.",["NASA_TH","EPA_GHG"]),
 ("Policy","No-burn harvesting (straw balers, mulching)",["PM2.5","PM10","CO"],"Decreases","Using crop residue instead of burning it removes the smoke source.","Moderate","High","Promoted for rice and sugarcane.",["WHO_FS"]),
 ("Climate","Climate change (hotter, drier seasons)",["O3","PM2.5"],"Increases","Heat boosts ozone and drought makes fires more likely.","Moderate","Medium","Longer fire seasons possible.",["EPA_HEAT"]),
 ("Climate","El Niño years (drier conditions)",["PM2.5"],"Increases","Drier years mean more and bigger fires in SE Asia.","Moderate","High","Linked to severe haze years in the region.",["EPA_HEAT","NASA_TH"]),
 ("Climate","Burning fossil fuels and biomass",["CO2","Black carbon"],"Increases","Burning releases CO2 (warming) and soot (warming + health).","Strong","High","Carbon link for the Anemo track.",["EPA_GHG"]),
]
TL = {"Source - burning":"Mostly hours to days (episodes) + season-long", "Source - transport":"Daily, every day","Source - industry":"Daily / continuous","Chemistry":"Hours (same day)","Weather":"Hours to days","Geography":"Permanent (where you live)","Time":"Hour of day / season","Indoor/outdoor":"While you are in that place","Policy":"Months to years","Climate":"Years"}
for cat, fac, pols, dirn, expl, strength, trel, tnote, srcs in D:
    n, u = src(srcs)
    for p in pols:
        add(Part="A. What affects air quality", Category=cat, Cause=fac, Effect=f"{p} level in the air", Pollutant=p,
            Direction=dirn, Strength=strength, Timeframe=TL[cat], Affected_group="Everyone in the area",
            Thailand_relevance=trel, Thailand_note=tnote, Simple_explanation=expl, Number_from_source="",
            Source=n, Source_URL=u, Anemo_use="Air level input / forecast & alerts")

# --- Region x month seasonal tendency (Thailand)
regions = {
 "Northern Thailand (Chiang Mai, Chiang Rai, Nan...)": {"high":[2,3,4],"mid":[1,5,12],"why":"Forest/crop burning + transboundary smoke + valley trapping","src":["NASA_TH","AQLI","MUELLER"],"conf":"Strong"},
 "Bangkok & vicinity": {"high":[12,1,2],"mid":[11,3,4],"why":"Traffic + industry + stable cool-season air + regional crop smoke","src":["NASA_TH"],"conf":"Strong"},
 "Central plains (Saraburi, Ayutthaya, Suphanburi...)": {"high":[12,1,2,3],"mid":[11,4],"why":"Sugarcane/rice burning + quarry/cement dust + stable air","src":["NASA_TH","AIR4THAI"],"conf":"Moderate"},
 "Northeast / Isan (Khon Kaen, Udon...)": {"high":[1,2,3],"mid":[12,4],"why":"Sugarcane and rice-straw burning + smoke from Laos","src":["NASA_TH","AIR4THAI"],"conf":"Moderate"},
 "East / EEC (Rayong, Chonburi)": {"high":[12,1,2],"mid":[11,3],"why":"Industry and ports; sea breeze helps; VOC/SO2 hotspots near estates","src":["AIR4THAI","EPA_SO2"],"conf":"Moderate"},
 "South (Hat Yai, Songkhla, Surat Thani...)": {"high":[],"mid":[8,9,10],"why":"Usually cleanest; occasional Indonesian fire haze in dry years","src":["AIR4THAI","WHO_FS"],"conf":"Limited"},
}
months = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]
for reg, d in regions.items():
    n, u = src(d["src"])
    for i, m in enumerate(months, 1):
        lvl = "High (higher chance of PM2.5 above 37.5 µg/m³ days)" if i in d["high"] else ("Medium" if i in d["mid"] else "Low (usually cleaner)")
        dirn = "Increases" if i in d["high"] else ("Mixed" if i in d["mid"] else "Decreases")
        add(Part="A. What affects air quality", Category="Region x month", Cause=f"Being in {reg} in {m}", Effect=f"Typical PM2.5 season level: {lvl}",
            Pollutant="PM2.5", Direction=dirn, Strength=d["conf"], Timeframe="Season", Affected_group="Everyone in the region",
            Thailand_relevance="High", Thailand_note=d["why"],
            Simple_explanation=f"Seasonal pattern for {reg.split(' (')[0]}: {d['why'].lower()}. Check Air4Thai history to confirm for your province.",
            Number_from_source="Bangkok: Jan-Feb avg ~40, May-Oct avg ~12 µg/m³ (NASA/GISTDA)" if reg.startswith("Bangkok") else "",
            Source=n, Source_URL=u, Anemo_use="Seasonal prior / 'risk season' warning")

# ================================================================ PART B: HEALTH EFFECTS
G = {
 "General population (healthy teens & adults)":"Baseline risk.",
 "Children (under 12)":"Breathe more air per kg of body weight, lungs still growing, spend time playing outside.",
 "Teenagers (grades 7-12)":"Lungs still developing; often active outdoors (sport, commute).",
 "Older adults (65+)":"Weaker heart/lungs and more hidden disease.",
 "People with asthma":"Airways already inflamed so they react faster to irritants.",
 "People with COPD / chronic lung disease":"Little spare lung capacity; flare-ups can be serious.",
 "People with heart disease":"Pollution stresses the heart and blood vessels.",
 "People with diabetes":"Higher baseline inflammation and heart risk.",
 "Pregnant women / unborn babies":"The fetus is very sensitive; exposure linked to birth outcomes.",
 "Outdoor workers (vendors, riders, traffic police, farmers)":"Many hours outdoors, often near traffic or smoke.",
 "People exercising outdoors / athletes":"Breathe faster and deeper, pulling pollution deeper into lungs.",
 "People with allergies / allergic rhinitis":"Nose and eyes react strongly to particles.",
 "Smokers":"Lungs already damaged; extra exposure adds up.",
 "Low-income households / no air filter":"Can't easily escape bad air (no AC/purifier, outdoor jobs).",
}
def groups_for(tags):
    m = {"resp":["Children (under 12)","Teenagers (grades 7-12)","Older adults (65+)","People with asthma","People with COPD / chronic lung disease","Outdoor workers (vendors, riders, traffic police, farmers)","People exercising outdoors / athletes","Smokers","Low-income households / no air filter"],
         "cv":["Older adults (65+)","People with heart disease","People with diabetes","Outdoor workers (vendors, riders, traffic police, farmers)","Smokers","Low-income households / no air filter"],
         "child":["Children (under 12)","Teenagers (grades 7-12)"],
         "preg":["Pregnant women / unborn babies"],
         "irrit":["Children (under 12)","People with asthma","People with allergies / allergic rhinitis","Outdoor workers (vendors, riders, traffic police, farmers)","People exercising outdoors / athletes"],
         "old":["Older adults (65+)","People with diabetes","People with heart disease"],
         "all":["Older adults (65+)","People with heart disease","People with COPD / chronic lung disease","Low-income households / no air filter","Outdoor workers (vendors, riders, traffic police, farmers)"],
         "cancer":["Smokers","Outdoor workers (vendors, riders, traffic police, farmers)","Older adults (65+)"],
         "metab":["People with diabetes","Older adults (65+)","Low-income households / no air filter"]}
    out = ["General population (healthy teens & adults)"]
    for t in tags:
        for g in m[t]:
            if g not in out: out.append(g)
    return out

ST, LT = "Short-term (hours to days)", "Long-term (months to years)"
# (pollutant, outcome, timeframe, evidence label, strength, explanation, group tags, sources, number)
H = [
 # PM2.5 short-term
 ("PM2.5","Death from any cause (more deaths on high-PM days)",ST,"EPA: causal; WHO meta-analysis","Strong","Deaths rise slightly on days with more PM2.5.",["all"],["EPA_PM","ORELLANO"],"Short-term all-cause mortality RR ~1.0065 per +10 µg/m³ (Orellano 2020)"),
 ("PM2.5","Heart attack (myocardial infarction)",ST,"EPA: causal (cardiovascular)","Strong","Particles can trigger clots and heart rhythm problems.",["cv"],["EPA_PM"],""),
 ("PM2.5","Stroke",ST,"EPA: causal (cardiovascular)","Strong","PM2.5 affects blood vessels and clotting.",["cv"],["EPA_PM"],""),
 ("PM2.5","Heart failure hospital visits",ST,"EPA: causal (cardiovascular)","Strong","Extra strain on a weak heart.",["cv"],["EPA_PM"],""),
 ("PM2.5","Irregular heartbeat (arrhythmia)",ST,"EPA: causal (cardiovascular)","Moderate","Particles affect nerves that control heartbeat.",["cv"],["EPA_PM"],""),
 ("PM2.5","Higher blood pressure",ST,"EPA: causal (cardiovascular)","Moderate","Blood vessels tighten after exposure.",["cv"],["EPA_PM"],""),
 ("PM2.5","Asthma attacks and emergency visits",ST,"EPA: likely causal (respiratory)","Strong","Particles irritate airways and trigger attacks.",["resp"],["EPA_PM","AIRNOW"],""),
 ("PM2.5","COPD flare-ups",ST,"EPA: likely causal (respiratory)","Strong","Inflamed lungs get worse quickly.",["resp"],["EPA_PM"],""),
 ("PM2.5","Respiratory infections (e.g., pneumonia)",ST,"EPA: likely causal (respiratory)","Moderate","Particles weaken lung defences against germs.",["resp"],["EPA_PM","GBD"],""),
 ("PM2.5","Reduced lung function (harder to breathe)",ST,"EPA: likely causal (respiratory)","Moderate","Airways narrow and swell for a while.",["resp"],["EPA_PM"],""),
 ("PM2.5","Cough, sore throat, chest tightness",ST,"AirNow / WHO health messages","Strong","Common irritation symptoms on smoky days.",["irrit"],["AIRNOW","AIRNOW_SMOKE"],""),
 ("PM2.5","Eye and nose irritation",ST,"AirNow / WHO health messages","Strong","Particles land on eyes and inside the nose.",["irrit"],["AIRNOW_SMOKE"],""),
 ("PM2.5","Missing school or work",ST,"Consequence of symptoms (AirNow guidance)","Moderate","Feeling sick or schools closing on very bad days.",["child"],["AIRNOW"],""),
 ("PM2.5","Lower exercise performance",ST,"AirNow guidance","Moderate","Lungs work less well during and after exposure.",["resp"],["AIRNOW"],""),
 # PM2.5 long-term
 ("PM2.5","Death from any cause (shorter life)",LT,"EPA: causal; WHO meta-analysis","Strong","Breathing dirty air for years shortens life.",["all"],["EPA_PM","CHEN_HOEK","AQLI"],"Long-term natural-cause mortality RR ~1.08 per +10 µg/m³ (Chen & Hoek 2020); Thailand avg life lost ~1.8 yr, North ~2.7 yr (AQLI 2025)"),
 ("PM2.5","Heart disease (ischaemic heart disease)",LT,"EPA: causal; GBD risk factor","Strong","Long exposure hardens and inflames arteries.",["cv"],["EPA_PM","GBD"],""),
 ("PM2.5","Stroke (long-term risk)",LT,"EPA: causal; GBD risk factor","Strong","Damaged blood vessels raise stroke risk.",["cv"],["EPA_PM","GBD"],""),
 ("PM2.5","Hardening of arteries (atherosclerosis)",LT,"EPA: causal (cardiovascular)","Moderate","Fat plaques build faster in arteries.",["cv"],["EPA_PM"],""),
 ("PM2.5","Lung cancer",LT,"IARC Group 1; EPA: likely causal (cancer)","Strong","Particles carry cancer-causing chemicals deep into lungs.",["cancer"],["IARC","EPA_PM","GBD"],""),
 ("PM2.5","COPD (developing chronic lung disease)",LT,"EPA: likely causal (respiratory); GBD","Strong","Years of irritation damage the lungs permanently.",["resp"],["EPA_PM","GBD"],""),
 ("PM2.5","New asthma in children",LT,"EPA: likely causal (respiratory)","Moderate","Growing lungs exposed to pollution may develop asthma.",["child"],["EPA_PM"],""),
 ("PM2.5","Slower lung growth in children",LT,"EPA: likely causal (respiratory)","Moderate","Lungs may not reach full size by adulthood.",["child"],["EPA_PM"],""),
 ("PM2.5","Low birth weight",LT,"EPA: suggestive; GBD risk factor","Moderate","Pollution may reduce oxygen and nutrients to the baby.",["preg"],["EPA_PM","GBD"],""),
 ("PM2.5","Preterm birth",LT,"EPA: suggestive; GBD risk factor","Moderate","Inflammation may trigger early birth.",["preg"],["EPA_PM","GBD"],""),
 ("PM2.5","Type 2 diabetes",LT,"EPA: suggestive (metabolic); GBD risk factor","Moderate","Inflammation affects how the body uses insulin.",["metab"],["EPA_PM","GBD"],""),
 ("PM2.5","Dementia / memory decline",LT,"EPA: likely causal (nervous system)","Limited","Tiny particles may affect the brain.",["old"],["EPA_PM"],""),
 ("PM2.5","Lower respiratory infections (long-term)",LT,"GBD risk factor","Moderate","Repeated damage weakens lung defences.",["resp"],["GBD"],""),
 # PM10 / dust
 ("PM10","Asthma and breathing symptoms",ST,"WHO AQG; EPA ISA","Moderate","Bigger particles irritate the nose, throat and upper airways.",["resp"],["WHO_AQG","EPA_PM"],""),
 ("PM10","Chronic lower respiratory disease hospital visits (North Thailand)",ST,"Thai study","Moderate","More visits for chronic lung disease on high-PM10 days.",["resp"],["MUELLER"],"IRR 1.020 per +10 µg/m³ PM10 same day (Mueller 2020, 8 northern provinces)"),
 ("PM10","Stroke-related hospital visits (North Thailand)",ST,"Thai study","Moderate","Higher stroke-related visits on higher-PM10 days (non-burning days).",["cv"],["MUELLER"],"IRR 1.020 per +10 µg/m³ PM10 same day (Mueller 2020)"),
 ("PM10","Death from any cause",ST,"WHO meta-analysis","Moderate","Slightly more deaths on high-PM10 days.",["all"],["ORELLANO","WHO_AQG"],""),
 ("PM10","Death from any cause",LT,"WHO meta-analysis","Moderate","Long-term exposure linked to shorter life.",["all"],["CHEN_HOEK","WHO_AQG"],""),
 ("PM10","Eye, nose and throat irritation",ST,"WHO health messages","Strong","Dust irritates exposed surfaces.",["irrit"],["WHO_FS"],""),
 # Biomass smoke
 ("Biomass/wildfire smoke","Asthma and COPD flare-ups",ST,"EPA Wildfire Smoke Guide","Strong","Smoke is a mix of fine particles and gases that inflame airways.",["resp"],["AIRNOW_SMOKE"],""),
 ("Biomass/wildfire smoke","Heart and stroke events",ST,"EPA Wildfire Smoke Guide","Moderate","Smoke PM2.5 stresses the heart like other PM2.5.",["cv"],["AIRNOW_SMOKE"],""),
 ("Biomass/wildfire smoke","Headache, tiredness, irritation",ST,"EPA Wildfire Smoke Guide","Moderate","Smoke gases and particles cause general symptoms.",["irrit"],["AIRNOW_SMOKE"],""),
 ("Biomass/wildfire smoke","Lung infections and reduced immunity",ST,"EPA Wildfire Smoke Guide","Moderate","Smoke damages lung defences.",["resp"],["AIRNOW_SMOKE"],""),
 ("Household solid-fuel smoke","Pneumonia in young children",LT,"WHO household air pollution","Strong","Indoor smoke doubles down on young lungs.",["child"],["WHO_HH"],""),
 ("Household solid-fuel smoke","COPD and lung cancer",LT,"WHO household air pollution","Strong","Years of cooking smoke damage lungs.",["cancer","resp"],["WHO_HH"],""),
 # Diesel / black carbon
 ("Diesel exhaust / black carbon","Lung cancer",LT,"IARC Group 1 (diesel)","Strong","Diesel soot contains cancer-causing chemicals.",["cancer"],["IARC_DIESEL"],""),
 ("Diesel exhaust / black carbon","Asthma symptoms near busy roads",ST,"EPA NOx ISA / PM ISA","Moderate","Traffic soot and gases irritate airways.",["resp"],["EPA_NO2","EPA_PM"],""),
 ("Diesel exhaust / black carbon","Heart and blood vessel effects",ST,"EPA PM ISA","Moderate","Soot is part of PM2.5 that harms the heart.",["cv"],["EPA_PM"],""),
 # Ozone
 ("O3","Asthma attacks and ER visits",ST,"EPA: causal (respiratory)","Strong","Ozone burns the lining of the airways like sunburn.",["resp"],["EPA_O3","AIRNOW"],""),
 ("O3","Reduced lung function, chest pain on deep breaths",ST,"EPA: causal (respiratory)","Strong","Hard to take a deep breath on high-ozone afternoons.",["resp"],["EPA_O3"],""),
 ("O3","Airway inflammation",ST,"EPA: causal (respiratory)","Strong","Ozone damages cells lining the lungs.",["resp"],["EPA_O3"],""),
 ("O3","Cough and throat irritation",ST,"EPA: causal (respiratory)","Strong","Common on sunny polluted afternoons.",["irrit"],["EPA_O3"],""),
 ("O3","Death (short-term)",ST,"WHO meta-analysis; EPA: suggestive","Moderate","Small rise in deaths on high-ozone days.",["all"],["ORELLANO","EPA_O3"],""),
 ("O3","Heart effects",ST,"EPA: likely causal (cardiovascular)","Limited","Possible effects on heart function.",["cv"],["EPA_O3"],""),
 ("O3","New asthma and lung damage",LT,"EPA: likely causal (respiratory)","Moderate","Years of ozone may cause lasting lung changes.",["child","resp"],["EPA_O3"],""),
 ("O3","Respiratory death",LT,"EPA: likely causal; GBD risk factor (COPD)","Moderate","Long ozone exposure linked to COPD deaths.",["resp"],["EPA_O3","GBD"],""),
 ("O3","Metabolic effects (blood sugar)",LT,"EPA: likely causal (metabolic)","Limited","Emerging evidence on metabolism.",["metab"],["EPA_O3"],""),
 # NO2
 ("NO2","Asthma attacks",ST,"EPA: causal (respiratory)","Strong","NO2 inflames airways and makes them over-sensitive.",["resp"],["EPA_NO2"],""),
 ("NO2","Breathing symptoms and ER visits",ST,"EPA: causal (respiratory)","Strong","Especially near busy roads.",["resp"],["EPA_NO2"],""),
 ("NO2","New asthma in children",LT,"EPA: likely causal (respiratory)","Moderate","Traffic NO2 linked to children developing asthma.",["child"],["EPA_NO2"],""),
 ("NO2","Heart effects",ST,"EPA: suggestive","Limited","Possible effects; hard to separate from traffic PM.",["cv"],["EPA_NO2"],""),
 ("NO2","Death",LT,"WHO AQG review","Moderate","Long-term NO2 linked to mortality.",["all"],["WHO_AQG"],""),
 ("NO2","Ozone and PM2.5 formation (indirect harm)",ST,"Chemistry","Strong","NO2 helps make ozone and particles in sunlight.",["all"],["EPA_O3","NASA_TH"],""),
 # SO2
 ("SO2","Airway narrowing (bronchoconstriction) in asthma",ST,"EPA: causal (respiratory)","Strong","Even a few minutes of high SO2 can tighten airways.",["resp"],["EPA_SO2"],""),
 ("SO2","Asthma ER visits",ST,"EPA: causal (respiratory)","Moderate","Worse when exercising near sources.",["resp"],["EPA_SO2"],""),
 ("SO2","Sulfate particle formation (PM2.5 harm)",ST,"Chemistry","Strong","SO2 turns into sulfate particles.",["all"],["EPA_PM","NASA_TH"],""),
 ("SO2","Eye and throat irritation",ST,"WHO health messages","Moderate","Sharp smell and stinging.",["irrit"],["WHO_FS"],""),
 # CO
 ("CO","Chest pain in people with heart disease",ST,"EPA: likely causal (cardiovascular)","Strong","CO reduces oxygen carried by blood.",["cv"],["EPA_CO"],""),
 ("CO","Headache, dizziness (high indoor levels)",ST,"EPA indoor air","Strong","Too little oxygen to the brain.",["irrit"],["EPA_IAQ","EPA_CO"],""),
 ("CO","Poisoning / death (enclosed spaces, charcoal indoors)",ST,"EPA indoor air","Strong","Very high CO in closed rooms can kill.",["all"],["EPA_IAQ"],""),
 ("CO","Effects on unborn baby",LT,"EPA: suggestive","Limited","CO crosses to the fetus.",["preg"],["EPA_CO"],""),
 # CO2 indoor
 ("CO2 (indoor, high)","Tiredness and poor concentration",ST,"EPA indoor air (ventilation marker)","Limited","High CO2 mostly means stale air with other pollutants.",["child"],["EPA_IAQ"],""),
 ("CO2 (global)","Climate change -> hotter weather -> more ozone and fires",LT,"EPA climate & air","Moderate","CO2 warms the planet, which makes air pollution worse later.",["all"],["EPA_GHG","EPA_HEAT"],""),
]
for pol, out, tf, ev, strength, expl, tags, srcs, num in H:
    n, u = src(srcs)
    for g in groups_for(tags):
        is_gen = g.startswith("General")
        thai = "High" if pol in ("PM2.5","PM10","Biomass/wildfire smoke") else ("Medium" if pol in ("O3","NO2","CO","Diesel exhaust / black carbon") else "Low-Medium")
        add(Part="B. How air affects health", Category=f"{pol} -> health", Cause=f"Exposure to {pol}", Effect=out, Pollutant=pol,
            Direction="Increases risk", Strength=strength, Timeframe=tf, Affected_group=g,
            Thailand_relevance=thai,
            Thailand_note={"PM2.5":"Whole country exceeds WHO guideline (AQLI)","PM10":"Burning season in North, construction/quarry dust","O3":"Exceeds 70 ppb often Feb-Apr in North; ~20% of days in Bangkok during ASIA-AQ","NO2":"Bangkok traffic","SO2":"Near Mae Moh, Map Ta Phut, ports","CO":"Burning, traffic, indoor charcoal"}.get(pol.split(" ")[0], "Common in Thai homes/streets"),
            Simple_explanation=expl + ("" if is_gen else f" Higher risk because: {G[g]}"),
            Number_from_source=num if is_gen else "",
            Source=n + ("" if is_gen else "; AirNow sensitive-groups guidance"),
            Source_URL=u + ("" if is_gen else " ; " + S["AIRNOW"][1]),
            Anemo_use=("Base relationship" if is_gen else "Personal sensitivity weight") + (f" | Evidence: {ev}"))

# ================================================================ PART C: DOSE / BAND x GROUP
bands = [
 ("0-15 µg/m³ (Blue, very good)", "Very low", "Normal activities for everyone.", "Low"),
 ("15.1-25 µg/m³ (Green, good)", "Low", "Normal activities; sensitive people watch for symptoms.", "Low"),
 ("25.1-37.5 µg/m³ (Yellow, moderate)", "Moderate", "Sensitive groups reduce long/hard outdoor activity; watch symptoms.", "Moderate"),
 ("37.6-75 µg/m³ (Orange, starting to affect health)", "High", "Everyone reduce outdoor activity; sensitive groups avoid it and use a mask outside.", "Strong"),
 ("75.1+ µg/m³ (Red, affects health)", "Very high", "Everyone avoid outdoor activity; stay indoors with filtered air; see a doctor if symptoms.", "Strong"),
]
for (band, lvl, act, strength), g in itertools.product(bands, G.keys()):
    is_gen = g.startswith("General")
    shift = "" if is_gen else " (risk higher than general population at the same level)"
    add(Part="C. Dose and personal risk", Category="PM2.5 band x group", Cause=f"24-h PM2.5 at {band}", Effect=f"Short-term health risk: {lvl}{shift}",
        Pollutant="PM2.5", Direction="Increases risk as band rises", Strength="Official guidance", Timeframe=ST, Affected_group=g,
        Thailand_relevance="High", Thailand_note="Thai PCD AQI bands (updated 1 June 2023; warning from 37.5, red from 75.1)",
        Simple_explanation=f"Advice: {act}" + ("" if is_gen else f" {G[g]}"),
        Number_from_source="WHO 24-h guideline 15 µg/m³; interim targets 75/50/37.5/25",
        Source=src(["TH_AQI","WHO_AQG","AIRNOW"])[0], Source_URL=src(["TH_AQI","WHO_AQG","AIRNOW"])[1],
        Anemo_use="Air level score (1-5) x sensitivity weight")

# time outside x activity level x band (dose = concentration x breathing x time)
acts = [("Resting / sitting outside","1x (baseline breathing)"),("Walking to school / bus stop","~2x breathing"),("Cycling / motorbike riding","~3-4x breathing; often next to traffic"),("Running / football / PE class","~4-6x+ breathing"),("Working outside all day (vendor, rider)","Long duration")]
times = ["< 1 hour","1-3 hours","> 3 hours"]
for (a, br), t, b in itertools.product(acts, times, [bands[2], bands[3], bands[4]]):
    add(Part="C. Dose and personal risk", Category="Time outside x activity x band", Cause=f"{a}, {t}, PM2.5 {b[0]}", Effect="Amount of PM2.5 breathed in (dose) goes up",
        Pollutant="PM2.5", Direction="Increases risk", Strength="Moderate", Timeframe=ST, Affected_group="Everyone (more for sensitive groups)",
        Thailand_relevance="High", Thailand_note="School PE, sports and commuting happen outdoors in Thai schools",
        Simple_explanation=f"Dose = how dirty the air is x how hard you breathe ({br}) x how long you stay. Longer and harder = more PM in your lungs.",
        Number_from_source="Breathing multipliers are approximate, for illustration (based on general exercise physiology); not a measured value",
        Source=src(["AIRNOW","AIRNOW_SMOKE"])[0], Source_URL=src(["AIRNOW","AIRNOW_SMOKE"])[1],
        Anemo_use="Time-outside weight (1.0-1.5) + activity intensity")

# ================================================================ PART D: PROTECTION
P = [
 ("Wearing a well-fitted N95/KN95 mask outdoors",["PM2.5","Biomass/wildfire smoke"],"Strong","Filters most fine particles if it seals well on the face. Does not block gases (O3, CO, NO2).",["AIRNOW_SMOKE"]),
 ("Wearing a surgical/cloth mask",["PM2.5"],"Limited","Gaps at the sides let fine particles in; much less protection than N95.",["AIRNOW_SMOKE"]),
 ("Running a HEPA purifier in the bedroom",["PM2.5","Biomass/wildfire smoke","PM10"],"Strong","Creates a 'clean room' with much lower indoor PM.",["EPA_CLEANER","AIRNOW_SMOKE"]),
 ("DIY box-fan filter",["PM2.5","Biomass/wildfire smoke"],"Moderate","Cheap way to filter a room; used during smoke events.",["AIRNOW_SMOKE"]),
 ("Closing windows and doors on bad-air days",["PM2.5","Biomass/wildfire smoke","O3"],"Moderate","Keeps outside pollution out (works best with a filter).",["AIRNOW_SMOKE","EPA_IAQ"]),
 ("Moving PE / sports indoors on orange-red days",["PM2.5","O3"],"Strong","Cuts the heavy-breathing dose.",["AIRNOW"]),
 ("Scheduling outdoor activity for lower-pollution hours",["O3","PM2.5","NO2"],"Moderate","Avoid afternoon for ozone; avoid rush hour/early morning for PM and NO2.",["AIRNOW","NASA_TH"]),
 ("Choosing routes away from busy roads",["NO2","PM2.5","Diesel exhaust / black carbon","CO"],"Moderate","Pollution drops quickly with distance from traffic.",["EPA_NO2"]),
 ("Using car recirculate mode in traffic",["NO2","PM2.5","CO"],"Moderate","Less exhaust sucked into the car.",["EPA_NO2"]),
 ("Keeping asthma inhaler and action plan ready",["PM2.5","O3","NO2","SO2"],"Strong","Fast treatment stops attacks getting worse.",["AIRNOW"]),
 ("Checking daily AQI before going out",["PM2.5","O3","PM10"],"Moderate","Lets you plan to reduce exposure.",["AIR4THAI","AIRNOW"]),
 ("Kitchen hood / ventilation while cooking",["PM2.5","NO2","CO"],"Moderate","Removes cooking smoke and gas fumes.",["EPA_IAQ"]),
 ("Not burning incense / mosquito coils indoors",["PM2.5","CO"],"Moderate","Removes an indoor source.",["EPA_IAQ"]),
 ("Never using charcoal/generators indoors",["CO"],"Strong","Prevents dangerous CO poisoning.",["EPA_IAQ"]),
 ("Smoke-free home",["PM2.5","CO"],"Strong","Removes the biggest indoor PM source.",["EPA_IAQ"]),
 ("Drinking water and resting when symptoms appear",["PM2.5","O3"],"Limited","Helps comfort; does not remove pollution.",["AIRNOW_SMOKE"]),
]
for prot, pols, strength, expl, srcs in P:
    n, u = src(srcs)
    for p in pols:
        for g in ["Everyone","Children (under 12)","People with asthma","Older adults (65+)","Outdoor workers (vendors, riders, traffic police, farmers)"]:
            add(Part="D. What lowers exposure", Category="Protection", Cause=prot, Effect=f"Less {p} reaches the lungs -> lower health risk", Pollutant=p,
                Direction="Decreases risk", Strength=strength, Timeframe="Immediate (while used)", Affected_group=g,
                Thailand_relevance="High" if p.startswith("PM") or p.startswith("Bio") else "Medium", Thailand_note="Practical for Thai homes and schools",
                Simple_explanation=expl, Number_from_source="", Source=n, Source_URL=u,
                Anemo_use="Recommendation engine / risk reducer")

# ================================================================ write
df = pd.DataFrame(rows)
df.insert(0, "ID", [f"R{i:04d}" for i in range(1, len(df)+1)])
cols = ["ID","Part","Category","Cause","Effect","Pollutant","Direction","Strength","Timeframe","Affected_group","Thailand_relevance","Thailand_note","Simple_explanation","Number_from_source","Source","Source_URL","Anemo_use"]
df = df[cols]
df.columns = [c.replace("_"," ") for c in cols]
df.to_csv(OUT + "anemo_air_health_relationships.csv", index=False, encoding="utf-8-sig")

summary = df.groupby(["Part"]).size().reset_index(name="Rows")
src_df = pd.DataFrame([{"Key":k,"Source":v[0],"URL":v[1]} for k,v in S.items()])
std = pd.DataFrame([
 ["PM2.5","24-hour","WHO guideline 15; interim 75/50/37.5/25","Thai standard 37.5 (since June 2023)","µg/m³"],
 ["PM2.5","Annual","WHO guideline 5; interim 35/25/15/10","Thai standard 15","µg/m³"],
 ["PM10","24-hour","WHO guideline 45; interim 150/100/75/50","","µg/m³"],
 ["PM10","Annual","WHO guideline 15; interim 70/50/30/20","","µg/m³"],
 ["O3","8-hour","WHO guideline 100; interim 160/120","","µg/m³"],
 ["O3","Peak season","WHO guideline 60; interim 100/70","","µg/m³"],
 ["NO2","Annual","WHO guideline 10; interim 40/30/20","","µg/m³"],
 ["NO2","24-hour","WHO guideline 25; interim 120/50","","µg/m³"],
 ["SO2","24-hour","WHO guideline 40; interim 125/50","","µg/m³"],
 ["CO","24-hour","WHO guideline 4; interim 7","","mg/m³"],
], columns=["Pollutant","Averaging time","WHO 2021","Thailand","Unit"])
with pd.ExcelWriter(OUT + "anemo_air_health_relationships.xlsx", engine="openpyxl") as w:
    df.to_excel(w, sheet_name="Relationships", index=False)
    summary.to_excel(w, sheet_name="Counts", index=False)
    std.to_excel(w, sheet_name="Standards", index=False)
    src_df.to_excel(w, sheet_name="Sources", index=False)
wb = load_workbook(OUT + "anemo_air_health_relationships.xlsx")
widths = {"A":8,"B":24,"C":22,"D":40,"E":40,"F":14,"G":14,"H":10,"I":22,"J":30,"K":10,"L":36,"M":60,"N":36,"O":45,"P":45,"Q":36}
for ws in wb.worksheets:
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="2F5D62")
    ws.freeze_panes = "A2"
    if ws.title == "Relationships":
        ws.auto_filter.ref = ws.dimensions
        for k, v in widths.items(): ws.column_dimensions[k].width = v
    else:
        for i in range(1, ws.max_column+1): ws.column_dimensions[get_column_letter(i)].width = 40
wb.save(OUT + "anemo_air_health_relationships.xlsx")
print(len(df)); print(summary.to_string())
print(df["Strength"].value_counts().to_string())
