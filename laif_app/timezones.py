"""Which country a device's time zone belongs to, for the Visitors page.

A phone or computer knows its own time zone ("Asia/Kuwait"), and nearly every
zone lies in one country, so the country can be told without looking up
anybody's internet address. The list comes from the browsers' own time zone
data (Unicode CLDR), with the older and newer spellings of each zone.
"""

_ZONES = {
    "Afghanistan": "Asia/Kabul",
    "Åland Islands": "Europe/Mariehamn",
    "Albania": "Europe/Tirane",
    "Algeria": "Africa/Algiers",
    "American Samoa": "Pacific/Pago_Pago Pacific/Samoa US/Samoa",
    "Andorra": "Europe/Andorra",
    "Angola": "Africa/Luanda",
    "Anguilla": "America/Anguilla",
    "Antigua and Barbuda": "America/Antigua",
    "Argentina": (
        "America/Argentina/Buenos_Aires America/Argentina/Catamarca America/Argentina/ComodRivadavia "
        "America/Argentina/Cordoba America/Argentina/Jujuy America/Argentina/La_Rioja "
        "America/Argentina/Mendoza America/Argentina/Rio_Gallegos America/Argentina/Salta "
        "America/Argentina/San_Juan America/Argentina/San_Luis America/Argentina/Tucuman "
        "America/Argentina/Ushuaia America/Buenos_Aires America/Catamarca America/Cordoba America/Jujuy "
        "America/Mendoza America/Rosario"
    ),
    "Armenia": "Asia/Yerevan",
    "Aruba": "America/Aruba",
    "Australia": (
        "Antarctica/Macquarie Australia/ACT Australia/Adelaide Australia/Brisbane Australia/Broken_Hill "
        "Australia/Canberra Australia/Currie Australia/Darwin Australia/Eucla Australia/Hobart "
        "Australia/LHI Australia/Lindeman Australia/Lord_Howe Australia/Melbourne Australia/NSW "
        "Australia/North Australia/Perth Australia/Queensland Australia/South Australia/Sydney "
        "Australia/Tasmania Australia/Victoria Australia/West Australia/Yancowinna"
    ),
    "Austria": "Europe/Vienna",
    "Azerbaijan": "Asia/Baku",
    "Bahamas": "America/Nassau",
    "Bahrain": "Asia/Bahrain",
    "Bangladesh": "Asia/Dacca Asia/Dhaka",
    "Barbados": "America/Barbados",
    "Belarus": "Europe/Minsk",
    "Belgium": "Europe/Brussels",
    "Belize": "America/Belize",
    "Benin": "Africa/Porto-Novo",
    "Bermuda": "Atlantic/Bermuda",
    "Bhutan": "Asia/Thimbu Asia/Thimphu",
    "Bolivia": "America/La_Paz",
    "Bosnia and Herzegovina": "Europe/Sarajevo",
    "Botswana": "Africa/Gaborone",
    "Brazil": (
        "America/Araguaina America/Bahia America/Belem America/Boa_Vista America/Campo_Grande "
        "America/Cuiaba America/Eirunepe America/Fortaleza America/Maceio America/Manaus America/Noronha "
        "America/Porto_Acre America/Porto_Velho America/Recife America/Rio_Branco America/Santarem "
        "America/Sao_Paulo Brazil/Acre Brazil/DeNoronha Brazil/East Brazil/West"
    ),
    "British Virgin Islands": "America/Tortola",
    "Brunei": "Asia/Brunei",
    "Bulgaria": "Europe/Sofia",
    "Burkina Faso": "Africa/Ouagadougou",
    "Burundi": "Africa/Bujumbura",
    "Cabo Verde": "Atlantic/Cape_Verde",
    "Cambodia": "Asia/Phnom_Penh",
    "Cameroon": "Africa/Douala",
    "Canada": (
        "America/Atikokan America/Blanc-Sablon America/Cambridge_Bay America/Coral_Harbour America/Creston "
        "America/Dawson America/Dawson_Creek America/Edmonton America/Fort_Nelson America/Glace_Bay "
        "America/Goose_Bay America/Halifax America/Inuvik America/Iqaluit America/Moncton America/Montreal "
        "America/Nipigon America/Pangnirtung America/Rainy_River America/Rankin_Inlet America/Regina "
        "America/Resolute America/St_Johns America/Swift_Current America/Thunder_Bay America/Toronto "
        "America/Vancouver America/Whitehorse America/Winnipeg America/Yellowknife Canada/Atlantic "
        "Canada/Central Canada/Eastern Canada/Mountain Canada/Newfoundland Canada/Pacific "
        "Canada/Saskatchewan Canada/Yukon"
    ),
    "Caribbean Netherlands": "America/Kralendijk",
    "Cayman Islands": "America/Cayman",
    "Central African Republic": "Africa/Bangui",
    "Chad": "Africa/Ndjamena",
    "Chile": (
        "America/Coyhaique America/Punta_Arenas America/Santiago Chile/Continental Chile/EasterIsland "
        "Pacific/Easter"
    ),
    "China": "Asia/Chongqing Asia/Chungking Asia/Harbin Asia/Kashgar Asia/Shanghai Asia/Urumqi",
    "Christmas Island": "Indian/Christmas",
    "Cocos Islands": "Indian/Cocos",
    "Colombia": "America/Bogota",
    "Comoros": "Indian/Comoro",
    "Congo (Brazzaville)": "Africa/Brazzaville",
    "Congo (DR Congo)": "Africa/Kinshasa Africa/Lubumbashi",
    "Cook Islands": "Pacific/Rarotonga",
    "Costa Rica": "America/Costa_Rica",
    "Croatia": "Europe/Zagreb",
    "Cuba": "America/Havana",
    "Curaçao": "America/Curacao",
    "Cyprus": "Asia/Famagusta Asia/Nicosia Europe/Nicosia",
    "Czechia": "Europe/Prague",
    "Côte d'Ivoire": "Africa/Abidjan",
    "Denmark": "Europe/Copenhagen",
    "Djibouti": "Africa/Djibouti",
    "Dominica": "America/Dominica",
    "Dominican Republic": "America/Santo_Domingo",
    "Ecuador": "America/Guayaquil Pacific/Galapagos",
    "Egypt": "Africa/Cairo",
    "El Salvador": "America/El_Salvador",
    "Equatorial Guinea": "Africa/Malabo",
    "Eritrea": "Africa/Asmara Africa/Asmera",
    "Estonia": "Europe/Tallinn",
    "Eswatini": "Africa/Mbabane",
    "Ethiopia": "Africa/Addis_Ababa",
    "Falkland Islands": "Atlantic/Stanley",
    "Faroe Islands": "Atlantic/Faeroe Atlantic/Faroe",
    "Fiji": "Pacific/Fiji",
    "Finland": "Europe/Helsinki",
    "France": "Europe/Paris",
    "French Guiana": "America/Cayenne",
    "French Polynesia": "Pacific/Gambier Pacific/Marquesas Pacific/Tahiti",
    "Gabon": "Africa/Libreville",
    "Gambia": "Africa/Banjul",
    "Georgia": "Asia/Tbilisi",
    "Germany": "Europe/Berlin Europe/Busingen",
    "Ghana": "Africa/Accra",
    "Gibraltar": "Europe/Gibraltar",
    "Greece": "Europe/Athens",
    "Greenland": "America/Danmarkshavn America/Godthab America/Nuuk America/Scoresbysund America/Thule",
    "Grenada": "America/Grenada",
    "Guadeloupe": "America/Guadeloupe",
    "Guam": "Pacific/Guam",
    "Guatemala": "America/Guatemala",
    "Guernsey": "Europe/Guernsey",
    "Guinea": "Africa/Conakry",
    "Guinea-Bissau": "Africa/Bissau",
    "Guyana": "America/Guyana",
    "Haiti": "America/Port-au-Prince",
    "Honduras": "America/Tegucigalpa",
    "Hong Kong": "Asia/Hong_Kong",
    "Hungary": "Europe/Budapest",
    "Iceland": "Atlantic/Reykjavik",
    "India": "Asia/Calcutta Asia/Kolkata",
    "Indonesia": "Asia/Jakarta Asia/Jayapura Asia/Makassar Asia/Pontianak Asia/Ujung_Pandang",
    "Iran": "Asia/Tehran",
    "Iraq": "Asia/Baghdad",
    "Ireland": "Europe/Dublin",
    "Isle of Man": "Europe/Isle_of_Man",
    "Israel": "Asia/Jerusalem Asia/Tel_Aviv",
    "Italy": "Europe/Rome",
    "Jamaica": "America/Jamaica",
    "Japan": "Asia/Tokyo",
    "Jersey": "Europe/Jersey",
    "Jordan": "Asia/Amman",
    "Kazakhstan": "Asia/Almaty Asia/Aqtau Asia/Aqtobe Asia/Atyrau Asia/Oral Asia/Qostanay Asia/Qyzylorda",
    "Kenya": "Africa/Nairobi",
    "Kiribati": "Pacific/Enderbury Pacific/Kanton Pacific/Kiritimati Pacific/Tarawa",
    "Kuwait": "Asia/Kuwait",
    "Kyrgyzstan": "Asia/Bishkek",
    "Laos": "Asia/Vientiane",
    "Latvia": "Europe/Riga",
    "Lebanon": "Asia/Beirut",
    "Lesotho": "Africa/Maseru",
    "Liberia": "Africa/Monrovia",
    "Libya": "Africa/Tripoli",
    "Liechtenstein": "Europe/Vaduz",
    "Lithuania": "Europe/Vilnius",
    "Luxembourg": "Europe/Luxembourg",
    "Macao": "Asia/Macao Asia/Macau",
    "Madagascar": "Indian/Antananarivo",
    "Malawi": "Africa/Blantyre",
    "Malaysia": "Asia/Kuala_Lumpur Asia/Kuching",
    "Maldives": "Indian/Maldives",
    "Mali": "Africa/Bamako Africa/Timbuktu",
    "Malta": "Europe/Malta",
    "Marshall Islands": "Pacific/Kwajalein Pacific/Majuro",
    "Martinique": "America/Martinique",
    "Mauritania": "Africa/Nouakchott",
    "Mauritius": "Indian/Mauritius",
    "Mayotte": "Indian/Mayotte",
    "Mexico": (
        "America/Bahia_Banderas America/Cancun America/Chihuahua America/Ciudad_Juarez America/Ensenada "
        "America/Hermosillo America/Matamoros America/Mazatlan America/Merida America/Mexico_City "
        "America/Monterrey America/Ojinaga America/Santa_Isabel America/Tijuana Mexico/BajaNorte "
        "Mexico/BajaSur Mexico/General"
    ),
    "Micronesia": "Pacific/Chuuk Pacific/Kosrae Pacific/Pohnpei Pacific/Ponape Pacific/Truk Pacific/Yap",
    "Moldova": "Europe/Chisinau Europe/Tiraspol",
    "Monaco": "Europe/Monaco",
    "Mongolia": "Asia/Choibalsan Asia/Hovd Asia/Ulaanbaatar Asia/Ulan_Bator",
    "Montenegro": "Europe/Podgorica",
    "Montserrat": "America/Montserrat",
    "Morocco": "Africa/Casablanca",
    "Mozambique": "Africa/Maputo",
    "Myanmar": "Asia/Rangoon Asia/Yangon",
    "Namibia": "Africa/Windhoek",
    "Nauru": "Pacific/Nauru",
    "Nepal": "Asia/Kathmandu Asia/Katmandu",
    "Netherlands": "Europe/Amsterdam",
    "New Caledonia": "Pacific/Noumea",
    "New Zealand": "Pacific/Auckland Pacific/Chatham",
    "Nicaragua": "America/Managua",
    "Niger": "Africa/Niamey",
    "Nigeria": "Africa/Lagos",
    "Niue": "Pacific/Niue",
    "Norfolk Island": "Pacific/Norfolk",
    "North Korea": "Asia/Pyongyang",
    "North Macedonia": "Europe/Skopje",
    "Northern Mariana Islands": "Pacific/Saipan",
    "Norway": "Europe/Oslo",
    "Oman": "Asia/Muscat",
    "Pakistan": "Asia/Karachi",
    "Palau": "Pacific/Palau",
    "Palestine": "Asia/Gaza Asia/Hebron",
    "Panama": "America/Panama",
    "Papua New Guinea": "Pacific/Bougainville Pacific/Port_Moresby",
    "Paraguay": "America/Asuncion",
    "Peru": "America/Lima",
    "Philippines": "Asia/Manila",
    "Pitcairn Islands": "Pacific/Pitcairn",
    "Poland": "Europe/Warsaw",
    "Portugal": "Atlantic/Azores Atlantic/Madeira Europe/Lisbon",
    "Puerto Rico": "America/Puerto_Rico",
    "Qatar": "Asia/Qatar",
    "Romania": "Europe/Bucharest",
    "Russia": (
        "Asia/Anadyr Asia/Barnaul Asia/Chita Asia/Irkutsk Asia/Kamchatka Asia/Khandyga Asia/Krasnoyarsk "
        "Asia/Magadan Asia/Novokuznetsk Asia/Novosibirsk Asia/Omsk Asia/Sakhalin Asia/Srednekolymsk "
        "Asia/Tomsk Asia/Ust-Nera Asia/Vladivostok Asia/Yakutsk Asia/Yekaterinburg Europe/Astrakhan "
        "Europe/Kaliningrad Europe/Kirov Europe/Moscow Europe/Samara Europe/Saratov Europe/Ulyanovsk "
        "Europe/Volgograd"
    ),
    "Rwanda": "Africa/Kigali",
    "Réunion": "Indian/Reunion",
    "Saint Barthélemy": "America/St_Barthelemy",
    "Saint Helena": "Atlantic/St_Helena",
    "Saint Kitts and Nevis": "America/St_Kitts",
    "Saint Lucia": "America/St_Lucia",
    "Saint Martin": "America/Marigot",
    "Saint Pierre and Miquelon": "America/Miquelon",
    "Saint Vincent and the Grenadines": "America/St_Vincent",
    "Samoa": "Pacific/Apia",
    "San Marino": "Europe/San_Marino",
    "Saudi Arabia": "Asia/Riyadh",
    "Senegal": "Africa/Dakar",
    "Serbia": "Europe/Belgrade",
    "Seychelles": "Indian/Mahe",
    "Sierra Leone": "Africa/Freetown",
    "Singapore": "Asia/Singapore",
    "Sint Maarten": "America/Lower_Princes",
    "Slovakia": "Europe/Bratislava",
    "Slovenia": "Europe/Ljubljana",
    "Solomon Islands": "Pacific/Guadalcanal",
    "Somalia": "Africa/Mogadishu",
    "South Africa": "Africa/Johannesburg",
    "South Korea": "Asia/Seoul",
    "South Sudan": "Africa/Juba",
    "Spain": "Africa/Ceuta Atlantic/Canary Europe/Madrid",
    "Sri Lanka": "Asia/Colombo",
    "Sudan": "Africa/Khartoum",
    "Suriname": "America/Paramaribo",
    "Svalbard and Jan Mayen": "Arctic/Longyearbyen Atlantic/Jan_Mayen",
    "Sweden": "Europe/Stockholm",
    "Switzerland": "Europe/Zurich",
    "Syria": "Asia/Damascus",
    "São Tomé and Príncipe": "Africa/Sao_Tome",
    "Taiwan": "Asia/Taipei",
    "Tajikistan": "Asia/Dushanbe",
    "Tanzania": "Africa/Dar_es_Salaam",
    "Thailand": "Asia/Bangkok",
    "Timor-Leste": "Asia/Dili",
    "Togo": "Africa/Lome",
    "Tokelau": "Pacific/Fakaofo",
    "Tonga": "Pacific/Tongatapu",
    "Trinidad and Tobago": "America/Port_of_Spain",
    "Tunisia": "Africa/Tunis",
    "Turkmenistan": "Asia/Ashgabat Asia/Ashkhabad",
    "Turks and Caicos Islands": "America/Grand_Turk",
    "Tuvalu": "Pacific/Funafuti",
    "Türkiye": "Asia/Istanbul Europe/Istanbul",
    "US Virgin Islands": "America/St_Thomas America/Virgin",
    "Uganda": "Africa/Kampala",
    "Ukraine": "Europe/Kiev Europe/Kyiv Europe/Simferopol Europe/Uzhgorod Europe/Zaporozhye",
    "United Arab Emirates": "Asia/Dubai",
    "United Kingdom": "Europe/Belfast Europe/London",
    "United States": (
        "America/Adak America/Anchorage America/Atka America/Boise America/Chicago America/Denver "
        "America/Detroit America/Fort_Wayne America/Indiana/Indianapolis America/Indiana/Knox "
        "America/Indiana/Marengo America/Indiana/Petersburg America/Indiana/Tell_City America/Indiana/Vevay "
        "America/Indiana/Vincennes America/Indiana/Winamac America/Indianapolis America/Juneau "
        "America/Kentucky/Louisville America/Kentucky/Monticello America/Knox_IN America/Los_Angeles "
        "America/Louisville America/Menominee America/Metlakatla America/New_York America/Nome "
        "America/North_Dakota/Beulah America/North_Dakota/Center America/North_Dakota/New_Salem "
        "America/Phoenix America/Shiprock America/Sitka America/Yakutat Pacific/Honolulu Pacific/Johnston "
        "US/Alaska US/Aleutian US/Arizona US/Central US/East-Indiana US/Eastern US/Hawaii US/Indiana-Starke "
        "US/Michigan US/Mountain US/Pacific"
    ),
    "Uruguay": "America/Montevideo",
    "Uzbekistan": "Asia/Samarkand Asia/Tashkent",
    "Vanuatu": "Pacific/Efate",
    "Vatican City": "Europe/Vatican",
    "Venezuela": "America/Caracas",
    "Vietnam": "Asia/Ho_Chi_Minh Asia/Saigon",
    "Wallis and Futuna": "Pacific/Wallis",
    "Western Sahara": "Africa/El_Aaiun",
    "Yemen": "Asia/Aden",
    "Zambia": "Africa/Lusaka",
    "Zimbabwe": "Africa/Harare",
}

_COUNTRY = {zone: country for country, zones in _ZONES.items() for zone in zones.split()}


def country_of(zone):
    """The country a time zone is in, or "" if it does not say."""
    return _COUNTRY.get(str(zone or ""), "")
