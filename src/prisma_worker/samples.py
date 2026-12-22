"""One small task per library, including the extra condition named in the design.

Each text runs as a normal calculation inside the finished image: no network, no new
native code, no writable file. ``checks`` must be a list of true values.
"""

SAMPLES: dict[str, str] = {
    # 9.1 time and calendar
    "python_dateutil": """
from datetime import datetime
from dateutil.relativedelta import relativedelta
from dateutil.rrule import rrule, MONTHLY
def evaluate(call):
    days = list(rrule(MONTHLY, count=3, bymonthday=-1, dtstart=datetime(2028, 1, 1)))
    return {"checks": [datetime(2028, 1, 31) + relativedelta(months=1) == datetime(2028, 2, 29),
                       [d.day for d in days] == [31, 29, 31]]}
""",
    "tzdata": """
import zoneinfo
from datetime import datetime, timedelta, timezone
import tzdata
def evaluate(call):
    zoneinfo.reset_tzpath(to=())
    zone = zoneinfo.ZoneInfo("Europe/Berlin")
    before = datetime(2030, 3, 31, 0, 59, tzinfo=timezone.utc).astimezone(zone)
    after = datetime(2030, 3, 31, 1, 0, tzinfo=timezone.utc).astimezone(zone)
    return {"checks": [before.hour == 1, after.hour == 3, after.utcoffset() == timedelta(hours=2)],
            "data": tzdata.IANA_VERSION}
""",
    "holidays": """
from datetime import date
import holidays
def evaluate(call):
    days = holidays.country_holidays("DE", subdiv="BY", years=2030)
    return {"checks": [date(2030, 1, 6) in days, date(2030, 4, 19) in days, date(2030, 1, 7) not in days]}
""",
    "workalendar": """
from datetime import date
from workalendar.europe import Germany
def evaluate(call):
    c = Germany()
    return {"checks": [not c.is_working_day(date(2030, 10, 3)), c.is_working_day(date(2030, 10, 4)),
                       c.add_working_days(date(2030, 4, 18), 1) == date(2030, 4, 23)]}
""",
    "convertdate": """
from convertdate import julian, hebrew
def evaluate(call):
    return {"checks": [julian.from_gregorian(2030, 1, 14) == (2030, 1, 1),
                       hebrew.to_gregorian(*hebrew.from_gregorian(2030, 1, 14)) == (2030, 1, 14)]}
""",
    "isodate": """
from datetime import timedelta
import isodate
def evaluate(call):
    try:
        isodate.parse_duration("PT5X")
        refused = False
    except isodate.ISO8601Error:
        refused = True
    return {"checks": [isodate.parse_duration("PT1H30M") == timedelta(minutes=90), refused]}
""",
    "icalendar": """
from icalendar import Calendar
TEXT = "BEGIN:VCALENDAR\\r\\nVERSION:2.0\\r\\nPRODID:x\\r\\nBEGIN:VEVENT\\r\\nUID:1\\r\\nDTSTAMP:20300101T000000Z\\r\\nDTSTART:20300102T100000Z\\r\\nSUMMARY:Probe\\r\\nEND:VEVENT\\r\\nEND:VCALENDAR\\r\\n"
def evaluate(call):
    event = Calendar.from_ical(TEXT).walk("VEVENT")[0]
    try:
        Calendar.from_ical("BEGIN:VCALENDAR\\r\\nBROKEN")
        refused = False
    except ValueError:
        refused = True
    return {"checks": [str(event["SUMMARY"]) == "Probe", event["DTSTART"].dt.day == 2, refused]}
""",
    "recurring_ical_events": """
from datetime import date
from itertools import islice
from icalendar import Calendar
import recurring_ical_events
TEXT = "BEGIN:VCALENDAR\\r\\nVERSION:2.0\\r\\nPRODID:x\\r\\nBEGIN:VEVENT\\r\\nUID:1\\r\\nDTSTAMP:20300101T000000Z\\r\\nDTSTART:20300102T100000Z\\r\\nRRULE:FREQ=DAILY\\r\\nEND:VEVENT\\r\\nEND:VCALENDAR\\r\\n"
def evaluate(call):
    found = recurring_ical_events.of(Calendar.from_ical(TEXT)).between(date(2030, 1, 5), date(2030, 1, 8))
    return {"checks": [len(list(islice(found, 10))) == 3]}
""",
    "croniter": """
from datetime import datetime
from croniter import croniter
def evaluate(call):
    horizon = croniter("0 0 30 2 *", datetime(2030, 1, 1), max_years_between_matches=1)
    try:
        horizon.get_next(datetime)
        bounded = False
    except ValueError:
        bounded = True
    return {"checks": [croniter("*/15 6 * * *", datetime(2030, 1, 1, 6, 1)).get_next(datetime)
                       == datetime(2030, 1, 1, 6, 15), bounded]}
""",
    # 9.2 astronomy
    "astral": """
from datetime import date
from astral import Observer
from astral.sun import sun
def evaluate(call):
    summer = sun(Observer(52.0, 13.0), date=date(2030, 6, 21))
    try:
        sun(Observer(80.0, 13.0), date=date(2030, 6, 21))
        polar = False
    except ValueError:
        polar = True
    return {"checks": [2 <= summer["sunrise"].hour <= 3, 19 <= summer["sunset"].hour <= 20, polar]}
""",
    "ephem": """
import ephem
def evaluate(call):
    full = ephem.next_full_moon("2030/1/1").datetime()
    return {"checks": [(full.month, full.day) == (1, 19)]}
""",
    "skyfield": """
from skyfield.api import Loader, wgs84, load
def evaluate(call):
    scale = load.timescale(builtin=True)
    moment = scale.utc(2030, 1, 1)
    place = wgs84.latlon(52.0, 13.0)
    return {"checks": [bool(abs(moment.tt - 2462502.5008) < 0.001), bool(abs(place.latitude.degrees - 52) < 1e-9)]}
""",
    "sgp4": """
from sgp4.api import Satrec
ONE = "1 25544U 98067A   19343.69339541  .00001764  00000-0  38792-4 0  9991"
TWO = "2 25544  51.6439 211.2001 0007417  17.6667  85.6398 15.50103472202482"
def evaluate(call):
    error, position, speed = Satrec.twoline2rv(ONE, TWO).sgp4(2458826.5, 0.8625)
    return {"checks": [error == 0, 6600 < sum(v * v for v in position) ** 0.5 < 6900]}
""",
    "jplephem": """
import numpy
from jplephem.calendar import compute_julian_date
from jplephem.spk import SPK
def evaluate(call):
    try:
        SPK.open("/nonexistent.bsp")
        local = False
    except OSError:
        local = True
    return {"checks": [compute_julian_date(2000, 1, 1.5) == 2451545.0, local]}
""",
    "pymeeus": """
from pymeeus.Epoch import Epoch
from pymeeus.Sun import Sun
def evaluate(call):
    equinox = Sun.get_equinox_solstice(2030, target="spring").get_date()
    return {"checks": [tuple(equinox[:2]) == (2030, 3), int(equinox[2]) == 20, Epoch.is_leap(2028)]}
""",
    "suntime": """
from datetime import datetime, timezone
from suntime import Sun, SunTimeException
def evaluate(call):
    try:
        Sun(80.0, 13.0).get_sunrise_time(datetime(2030, 6, 21, tzinfo=timezone.utc))
        polar = False
    except SunTimeException:
        polar = True
    rise = Sun(52.0, 13.0).get_sunrise_time(datetime(2030, 6, 21, tzinfo=timezone.utc))
    return {"checks": [2 <= rise.hour <= 3, polar]}
""",
    "astropy": """
from astropy.utils import iers
iers.conf.auto_download = False
from astropy.time import Time
from astropy import units
def evaluate(call):
    return {"checks": [bool(abs(Time("2030-01-01", scale="utc").jd - 2462502.5) < 1e-9),
                       bool((1 * units.km).to_value(units.m) == 1000)]}
""",
    "pyerfa": """
import erfa
def evaluate(call):
    first, second = erfa.cal2jd(2030, 1, 1)
    return {"checks": [bool(first + second == 2462502.5)]}
""",
    "pyluach": """
from pyluach import dates
def evaluate(call):
    return {"checks": [dates.GregorianDate(2030, 1, 14).to_heb().to_greg().tuple() == (2030, 1, 14)]}
""",
    # 9.3 mathematics and statistics
    "numpy": """
import numpy
def evaluate(call):
    values = numpy.array([1.0, 2.0, numpy.nan, 4.0])
    solved = numpy.linalg.solve(numpy.array([[2.0, 0.0], [0.0, 4.0]]), numpy.array([2.0, 8.0]))
    return {"checks": [abs(float(numpy.nanmean(values)) - 7 / 3) < 1e-12, solved.tolist() == [1.0, 2.0]]}
""",
    "scipy": """
import numpy
from scipy import interpolate, optimize, signal, stats
def evaluate(call):
    smooth = signal.savgol_filter(numpy.arange(9.0), 5, 2)
    line = stats.linregress([0, 1, 2], [1, 3, 5])
    root = optimize.brentq(lambda x: x * x - 2, 0, 2)
    return {"checks": [bool(numpy.allclose(smooth, numpy.arange(9.0))), bool(abs(line.slope - 2) < 1e-12),
                       abs(root - 2 ** 0.5) < 1e-9, float(interpolate.make_interp_spline([0, 1], [0, 2], 1)(0.5)) == 1.0]}
""",
    "pandas": """
import pandas
def evaluate(call):
    frame = pandas.Series([1.0, None, 3.0], index=pandas.date_range("2030-01-01", periods=3, freq="h"))
    return {"checks": [frame.interpolate().tolist() == [1.0, 2.0, 3.0], float(frame.resample("3h").sum().iloc[0]) == 4.0]}
""",
    "sympy": """
import sympy
def evaluate(call):
    x = sympy.Symbol("x")
    return {"checks": [sympy.diff(x ** 3, x) == 3 * x ** 2, sympy.solve(x ** 2 - 4, x) == [-2, 2]]}
""",
    "mpmath": """
import mpmath
def evaluate(call):
    with mpmath.workdps(30):
        text = mpmath.nstr(mpmath.sqrt(2), 25)
    return {"checks": [text.startswith("1.41421356237309504880168"), mpmath.mp.dps == 15]}
""",
    "statsmodels": """
import numpy
import statsmodels.api as models
def evaluate(call):
    x = numpy.arange(10.0)
    fit = models.OLS(2 * x + 1, models.add_constant(x)).fit()
    return {"checks": [bool(numpy.allclose(fit.params, [1, 2]))]}
""",
    "scikit_learn": """
import numpy
from sklearn.cluster import KMeans
def evaluate(call):
    labels = KMeans(n_clusters=2, n_init=1, random_state=0).fit_predict(numpy.array([[0.0], [0.1], [9.0], [9.1]]))
    return {"checks": [labels[0] == labels[1] != labels[2] == labels[3]] and [bool(labels[0] != labels[2])]}
""",
    "sortedcontainers": """
from sortedcontainers import SortedList
def evaluate(call):
    values = SortedList([3, 1, 2]); values.add(0)
    return {"checks": [list(values) == [0, 1, 2, 3], values.bisect(1) == 2]}
""",
    "uncertainties": """
from uncertainties import ufloat
def evaluate(call):
    total = ufloat(3, 0.3) + ufloat(4, 0.4)
    return {"checks": [abs(total.s - 0.5) < 1e-12, total.n == 7]}
""",
    "networkx": """
import networkx
def evaluate(call):
    graph = networkx.Graph([(1, 2), (2, 3), (4, 5)])
    return {"checks": [networkx.shortest_path(graph, 1, 3) == [1, 2, 3], networkx.number_connected_components(graph) == 2]}
""",
    # 9.4 signals, colours and images
    "pywavelets": """
import numpy, pywt
def evaluate(call):
    data = numpy.arange(8.0)
    return {"checks": [bool(numpy.allclose(pywt.waverec(pywt.wavedec(data, "db1"), "db1"), data))]}
""",
    "filterpy": """
import numpy
from filterpy.kalman import KalmanFilter
def evaluate(call):
    f = KalmanFilter(dim_x=1, dim_z=1)
    f.F = f.H = numpy.eye(1); f.P *= 10; f.R *= 1; f.Q *= 0.01
    for _ in range(50):
        f.predict(); f.update(5.0)
    return {"checks": [abs(float(f.x[0, 0]) - 5) < 0.01]}
""",
    "bottleneck": """
import numpy, bottleneck
def evaluate(call):
    return {"checks": [bottleneck.move_mean(numpy.array([1.0, 2.0, 3.0]), 2)[1:].tolist() == [1.5, 2.5]]}
""",
    "rapidfuzz": """
from rapidfuzz import fuzz, process
def evaluate(call):
    return {"checks": [fuzz.ratio("abc", "abc") == 100, process.extractOne("kuche", ["kueche", "bad"])[0] == "kueche"]}
""",
    "colorspacious": """
import numpy
from colorspacious import cspace_convert, deltaE
def evaluate(call):
    white = cspace_convert([1, 1, 1], "sRGB1", "CIELab")
    return {"checks": [abs(float(white[0]) - 100) < 0.01, float(deltaE([1, 1, 1], [1, 1, 1], input_space="sRGB1")) == 0]}
""",
    "webcolors": """
import webcolors
def evaluate(call):
    return {"checks": [webcolors.name_to_hex("red") == "#ff0000", webcolors.hex_to_rgb("#00ff00").green == 255]}
""",
    "colour_science": """
import numpy, colour
def evaluate(call):
    x, y = colour.temperature.CCT_to_xy_CIE_D(6504.38938305)
    return {"checks": [abs(float(x) - 0.3127) < 0.001, abs(float(y) - 0.3291) < 0.001]}
""",
    "pillow": """
import io
from PIL import Image
Image.MAX_IMAGE_PIXELS = 1000000
def evaluate(call):
    buffer = io.BytesIO(); Image.new("RGB", (4, 4), (255, 0, 0)).save(buffer, "PNG"); data = buffer.getvalue()
    picture = Image.open(io.BytesIO(data)); picture.load()
    try:
        broken = Image.open(io.BytesIO(data[:40])); broken.load(); refused = False
    except (OSError, SyntaxError):
        refused = True
    big = io.BytesIO(); Image.new("1", (2000, 1500)).save(big, "PNG")
    try:
        Image.open(io.BytesIO(big.getvalue())); bounded = False
    except Image.DecompressionBombError:
        bounded = True
    return {"checks": [picture.getpixel((1, 1)) == (255, 0, 0), refused, bounded]}
""",
    "imageio": """
import io, numpy
import imageio.v3 as images
def evaluate(call):
    data = images.imwrite("<bytes>", numpy.zeros((4, 4, 3), dtype="uint8"), extension=".png")
    return {"checks": [images.imread(data, extension=".png").shape == (4, 4, 3)]}
""",
    # 9.5 units and geography
    "pint": """
import pint
def evaluate(call):
    units = pint.UnitRegistry()
    try:
        units.Quantity(1, "meter") + units.Quantity(1, "second"); refused = False
    except pint.DimensionalityError:
        refused = True
    return {"checks": [abs(units.Quantity(20, "degC").to("degF").magnitude - 68) < 1e-9, refused]}
""",
    "babel": """
from babel.numbers import format_decimal
def evaluate(call):
    return {"checks": [format_decimal(1234.5, locale="de_DE") == "1.234,5"]}
""",
    "geographiclib": """
from geographiclib.geodesic import Geodesic
def evaluate(call):
    return {"checks": [abs(Geodesic.WGS84.Inverse(0, 0, 0, 1)["s12"] - 111319.49) < 0.01]}
""",
    "geopy": """
from geopy.distance import geodesic
def evaluate(call):
    return {"checks": [abs(geodesic((0, 0), (0, 1)).km - 111.31949) < 0.001]}
""",
    "shapely": """
from shapely.geometry import Point, Polygon
def evaluate(call):
    area = Polygon([(0, 0), (2, 0), (2, 2), (0, 2)])
    return {"checks": [area.contains(Point(1, 1)), not area.contains(Point(3, 3)), Polygon().is_empty]}
""",
    "pyproj": """
from pyproj import Transformer, network
def evaluate(call):
    x, y = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True).transform(1, 0)
    return {"checks": [abs(x - 111319.49) < 0.01, abs(y) < 1e-6, not network.is_network_enabled()]}
""",
    "haversine": """
from haversine import haversine
def evaluate(call):
    return {"checks": [abs(haversine((0, 0), (0, 1)) - 111.195) < 0.01]}
""",
    "pycountry": """
import pycountry
def evaluate(call):
    return {"checks": [pycountry.countries.get(alpha_2="DE").alpha_3 == "DEU", pycountry.countries.get(alpha_2="XX") is None]}
""",
    "timezonefinder": """
from timezonefinder import TimezoneFinder
def evaluate(call):
    return {"checks": [TimezoneFinder().timezone_at(lng=13.4, lat=52.5) == "Europe/Berlin"]}
""",
    # 9.6 weather, energy and fluid properties
    "psychrolib": """
import psychrolib
def evaluate(call):
    psychrolib.SetUnitSystem(psychrolib.SI)
    return {"checks": [bool(abs(psychrolib.GetTDewPointFromRelHum(20.0, 0.5) - 9.27) < 0.05)]}
""",
    "metpy": """
from metpy.calc import dewpoint_from_relative_humidity
from metpy.units import units
def evaluate(call):
    dew = dewpoint_from_relative_humidity(units.Quantity(20, "degC"), units.Quantity(50, "percent"))
    return {"checks": [abs(float(dew.to("degC").magnitude) - 9.27) < 0.1]}
""",
    "pvlib": """
import pandas
from pvlib import solarposition
def evaluate(call):
    moment = pandas.DatetimeIndex(["2030-06-21T11:00:00Z"])
    height = float(solarposition.get_solarposition(moment, 52.0, 13.0)["elevation"].iloc[0])
    return {"checks": [60 < height < 62]}
""",
    "windpowerlib": """
import numpy
from windpowerlib import power_output
def evaluate(call):
    output = power_output.power_curve(numpy.array([5.0]), numpy.array([0.0, 10.0]), numpy.array([0.0, 100.0]))
    return {"checks": [abs(float(output[0]) - 50) < 1e-9]}
""",
    "pythermalcomfort": """
from pythermalcomfort.models import heat_index_rothfusz
def evaluate(call):
    return {"checks": [35 < float(heat_index_rothfusz(tdb=32, rh=60).hi) < 39]}
""",
    "rainflow": """
import rainflow
def evaluate(call):
    return {"checks": [dict(rainflow.count_cycles([0, 2, 0])).get(2) == 1.0, rainflow.count_cycles([]) == []]}
""",
    "fluids": """
import fluids
def evaluate(call):
    return {"checks": [abs(fluids.Reynolds(V=2.0, D=0.1, rho=1000.0, mu=0.001) - 200000) < 1e-6]}
""",
    "coolprop": """
from CoolProp.CoolProp import PropsSI
def evaluate(call):
    return {"checks": [abs(PropsSI("T", "P", 101325, "Q", 0, "Water") - 373.124) < 0.01]}
""",
    # 9.7 formats and validation
    "pyyaml": """
import yaml
def evaluate(call):
    try:
        yaml.safe_load("!!python/object/apply:os.getcwd []"); refused = False
    except yaml.YAMLError:
        refused = True
    return {"checks": [yaml.safe_load("a: [1, 2]") == {"a": [1, 2]}, refused]}
""",
    "ruamel_yaml": """
import io
from ruamel.yaml import YAML
def evaluate(call):
    reader = YAML(typ="safe", pure=True)
    return {"checks": [reader.load("a: 1") == {"a": 1}]}
""",
    "msgpack": """
import msgpack
def evaluate(call):
    try:
        msgpack.unpackb(b"\\x81"); refused = False
    except ValueError:
        refused = True
    return {"checks": [msgpack.unpackb(msgpack.packb({"a": 1})) == {"a": 1}, refused]}
""",
    "cbor2": """
import cbor2
def evaluate(call):
    try:
        cbor2.loads(b"\\x82\\x01"); refused = False
    except cbor2.CBORDecodeError:
        refused = True
    return {"checks": [cbor2.loads(cbor2.dumps([1, "a"])) == [1, "a"], refused]}
""",
    "defusedxml": """
from defusedxml import ElementTree, EntitiesForbidden
BOMB = '<!DOCTYPE a [<!ENTITY b "c">]><a>&b;</a>'
def evaluate(call):
    try:
        ElementTree.fromstring(BOMB); refused = False
    except EntitiesForbidden:
        refused = True
    return {"checks": [ElementTree.fromstring("<a>1</a>").text == "1", refused]}
""",
    "tomli_w": """
import tomllib
import tomli_w
def evaluate(call):
    return {"checks": [tomllib.loads(tomli_w.dumps({"a": {"b": 1}})) == {"a": {"b": 1}}]}
""",
    "jsonschema": """
import jsonschema
def evaluate(call):
    check = jsonschema.Draft202012Validator({"type": "integer", "minimum": 1})
    return {"checks": [check.is_valid(2), not check.is_valid(0)]}
""",
    "pydantic": """
from pydantic import BaseModel, ValidationError
class Value(BaseModel):
    number: int
def evaluate(call):
    try:
        Value(number="x"); refused = False
    except ValidationError:
        refused = True
    return {"checks": [Value(number=3).number == 3, refused]}
""",
    "attrs": """
import attrs
@attrs.define
class Value:
    number: int = attrs.field(validator=attrs.validators.instance_of(int))
def evaluate(call):
    try:
        Value("x"); refused = False
    except TypeError:
        refused = True
    return {"checks": [Value(3).number == 3, refused]}
""",
    # 9.8 queries, comparisons and helpers
    "jmespath": """
import jmespath
def evaluate(call):
    return {"checks": [jmespath.search("a[?b>`1`].b", {"a": [{"b": 1}, {"b": 2}]}) == [2], jmespath.search("x", {}) is None]}
""",
    "jsonpointer": """
import jsonpointer
def evaluate(call):
    return {"checks": [jsonpointer.resolve_pointer({"a": [1, 2]}, "/a/1") == 2, jsonpointer.resolve_pointer({}, "/x", None) is None]}
""",
    "jsonpatch": """
import jsonpatch
def evaluate(call):
    patch = jsonpatch.make_patch({"a": 1}, {"a": 2})
    return {"checks": [patch.apply({"a": 1}) == {"a": 2}, [step["path"] for step in patch.patch] == ["/a"]]}
""",
    "deepdiff": """
from deepdiff import DeepDiff
def evaluate(call):
    return {"checks": [DeepDiff({"a": 1}, {"a": 1}) == {}, "values_changed" in DeepDiff({"a": 1}, {"a": 2}, max_diffs=100)]}
""",
    "more_itertools": """
from more_itertools import windowed
def evaluate(call):
    return {"checks": [list(windowed([1, 2, 3], 2)) == [(1, 2), (2, 3)]]}
""",
    "cachetools": """
from cachetools import LRUCache
def evaluate(call):
    cache = LRUCache(maxsize=2)
    for key in range(3):
        cache[key] = key
    return {"checks": [list(cache) == [1, 2]]}
""",
    "intervaltree": """
from intervaltree import IntervalTree
def evaluate(call):
    tree = IntervalTree.from_tuples([(1, 5, "a"), (4, 9, "b")])
    return {"checks": [len(tree[4]) == 2, len(tree[9]) == 0]}
""",
    "python_slugify": """
from slugify import slugify
def evaluate(call):
    return {"checks": [slugify("Küche und Bad") == "kuche-und-bad", slugify("Küche", replacements=[["ü", "ue"]]) == "kueche"]}
""",
    "packaging": """
from packaging.version import Version
def evaluate(call):
    return {"checks": [Version("1.10") > Version("1.9"), Version("2.0b1").is_prerelease]}
""",
    "referencing": """
from referencing import Registry, Resource
from referencing.exceptions import Unresolvable
from referencing.jsonschema import DRAFT202012
def evaluate(call):
    registry = Registry().with_resource("urn:a", Resource(contents={"type": "string"}, specification=DRAFT202012))
    try:
        registry.resolver().lookup("https://example.invalid/x"); local = False
    except Unresolvable:
        local = True
    return {"checks": [registry.resolver().lookup("urn:a").contents == {"type": "string"}, local]}
""",
}
