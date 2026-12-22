"""NEPSE brokers and the page where their clients sign in to trade.

Names and numbers were matched between two public lists (hamroshare.com.np and punji.app). Most
brokers use NEPSE's shared TMS at tmsNN.nepsetms.com.np; the ones in OWN_TMS run their own system.
Every address was opened on 2026-12-23, and the own systems were checked against the broker's
website or the broker's name on the login page. NEPSE's own list is the final word: nepalstock.com.np.

NEPSE Alpha only links to these pages. It never asks for, receives or stores a broker password.
"""
from __future__ import annotations

BROKERS: dict[int, str] = {
    1: "Kumari Securities",
    3: "Arun Securities",
    4: "Opal Securities Investment",
    5: "Market Securities & Exchange",
    6: "Agrawal Securities",
    7: "J.F. Securities",
    8: "Ashutosh Brokerage & Securities (also listed as Brilliant Securities)",
    10: "Pragyan Securities",
    11: "Malla & Malla Stock Broking Company",
    13: "Thrive Brokerage House",
    14: "Nepal Stock House",
    16: "Primo Securities",
    17: "ABC Securities",
    18: "Sagarmatha Securities",
    19: "Nepal Investment And Securities Trading",
    20: "Sipla Securities",
    21: "Midas Stock Broking Company",
    22: "Siprabi Securities",
    25: "Sweta Securities",
    26: "Asian Securities",
    28: "Shree Krishna Securities",
    29: "Trisul Securities & Investment",
    32: "Premier Securities Company",
    33: "Dakshinkali Investment & Securities",
    34: "Vision Securities",
    35: "Kohinoor Investment & Securities",
    36: "Secured Securities",
    37: "Swarna Laxmi Securities",
    38: "Dipshikha Dhitopatra Karobar",
    39: "Sumeru Securities",
    40: "Creative Securities",
    41: "Linch Stock Market",
    42: "Sani Securities Company",
    43: "South Asian Bulls",
    44: "Dynamic Money Managers Securities",
    45: "Imperial Securities Company",
    46: "Kalika Securities",
    47: "Neev Securities",
    48: "Trishakti Securities",
    49: "Online Securities",
    50: "Cristal Kanchanjanga Securities",
    51: "Oxford Securities",
    52: "Sundhara Securities",
    53: "Investment Management Nepal",
    54: "Sewa Securities",
    55: "Bhrikuti Stock Broking Company",
    56: "Sri Hari Securities",
    57: "Aryatara Investment & Securities",
    58: "Naasa Securities",
    59: "Deevyaa Securities & Stock House",
    61: "Bhole Ganesh Securities",
    62: "Capital Max Securities",
    63: "Himalayan Brokerage Company",
    64: "Sun Securities",
    65: "Sharepro Securities",
    66: "Miyo Securities",
    67: "Property Wizard",
    68: "Elite Stock House",
    69: "Index Securities",
    70: "Infinity Securities",
    71: "Shubhakamana Securities",
    72: "Hatemalo Financial Services",
    73: "Money World Share Exchange",
    74: "Kalash Stock Market",
    75: "Mega Stock Markets (also listed as N.I.M.B. Stock Markets)",
    76: "Machhapuchchhre Securities",
    78: "Garima Securities",
    79: "Pahi Investment",
    80: "Indira Securities",
    81: "Aakashbhairab Securities",
    82: "N.M.B. Securities",
    83: "Sanima Securities",
    84: "Milky Way Share Broker Company",
    85: "Capital Hub",
    86: "Stoxkarts Securities",
    87: "S.P.S.A. Securities",
    88: "Blue Chip Securities",
    89: "JBNL Securities (also listed as Global IME Securities)",
    90: "Sajilo Broker",
    91: "C.B.I.L. Securities (also listed as Citizens Share Broker)",
    92: "Roadshow Securities",
    93: "Beni Securities",
    94: "K.B.L. Securities",
    95: "Magnet Securities and Investment Company",
    96: "Himalayan Securities",
    97: "R.B.B. Securities Company",
    98: "Trademow Securities",
    99: "Prabhu Stock Market",
    100: "Sunrise Securities",
    101: "Apple Securities",
}

OWN_TMS: dict[int, str] = {
    3: "https://tms.arunsecurities.com/atsweb/login",
    4: "https://tms.opalsecurities.com.np/atsweb/login",
    10: "https://tms.pragyansecurities10.com.np/atsweb/login",
    14: "https://tms.stockhouse.com.np/atsweb/login",
    25: "https://tms.swetasecurities.com/atsweb/login",
    34: "https://tms.visionsecurities.com.np/atsweb/login",
    36: "https://tms.ssl.com.np/atsweb/login",
    37: "https://tms.swarnalaxmisecurities.com.np/atsweb/login",
    44: "https://tms.dynamic44.com/atsweb/login",
    46: "https://tms.kalikasecurities.com/atsweb/login",
    58: "https://x.naasasecurities.com.np/login",
    63: "https://tms.himalayanbrokerage.com/atsweb/login",
    64: "https://tms.sunsecurities.com/atsweb/login",
    65: "https://tms.shareprosecurities.com/atsweb/login",
    67: "https://tms.propertywizardlimited.com/atsweb/login",
    75: "https://tms.nimbstock.com.np/atsweb/login",
    92: "https://tms.roadshowsecurities.com.np/atsweb/login",
    98: "https://tms98.trademow.com/login",
}

# The address on Garima's own website does not exist, and neither does the NEPSE one.
NO_TMS = {78}


def tms_url(number: int) -> str | None:
    """Always from the lists above, never from user input, so a link can't lead to a fake login page."""
    if number not in BROKERS or number in NO_TMS:
        return None
    return OWN_TMS.get(number) or f"https://tms{number:02d}.nepsetms.com.np/login"


def broker_list() -> list[dict]:
    return [{"number": n, "name": name, "tms_url": tms_url(n)} for n, name in BROKERS.items()]
