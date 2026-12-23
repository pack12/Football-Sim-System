"""Invented teams and people. Any match with somebody real is a coincidence."""
from __future__ import annotations

import random

# conference, division, city, nickname, first color, second color
TEAMS = (
    ("East", "North", "Boston", "Harbormen", "#16324f", "#d8dee6"),
    ("East", "North", "Buffalo", "Blizzard", "#3f8fd0", "#f2f2ee"),
    ("East", "North", "New York", "Empires", "#2b2b30", "#c9a227"),
    ("East", "North", "Albany", "Ironworks", "#7a2e1d", "#e3d5c3"),
    ("East", "Atlantic", "Philadelphia", "Founders", "#5a2a82", "#e6def0"),
    ("East", "Atlantic", "Baltimore", "Privateers", "#1b1b1f", "#c8362d"),
    ("East", "Atlantic", "Washington", "Monuments", "#8c1c2f", "#efe9dc"),
    ("East", "Atlantic", "Richmond", "Rapids", "#1c7c8c", "#e2f0f2"),
    ("East", "Central", "Pittsburgh", "Forge", "#d98e04", "#2b2b30"),
    ("East", "Central", "Cleveland", "Engines", "#c4511b", "#f0e6dc"),
    ("East", "Central", "Columbus", "Aviators", "#4a6fa5", "#f2f2ee"),
    ("East", "Central", "Detroit", "Motors", "#23408e", "#c7ccd4"),
    ("East", "South", "Atlanta", "Firebirds", "#c42021", "#f4d9c6"),
    ("East", "South", "Charlotte", "Monarchs", "#6b2d8f", "#e8c547"),
    ("East", "South", "Orlando", "Solars", "#ee9b1c", "#3b2f63"),
    ("East", "South", "Miami", "Tides", "#1fa3b3", "#f5e3d0"),
    ("West", "Central", "Chicago", "Gale", "#1d2f5e", "#e8833a"),
    ("West", "Central", "Milwaukee", "Brewmasters", "#b5872b", "#22283a"),
    ("West", "Central", "St. Louis", "Archers", "#a3263a", "#dfe3ea"),
    ("West", "Central", "Minneapolis", "Northmen", "#4b2e83", "#f0c14b"),
    ("West", "South", "Dallas", "Wranglers", "#2a5caa", "#e9e4d8"),
    ("West", "South", "Houston", "Gushers", "#d1382c", "#dbe7f3"),
    ("West", "South", "San Antonio", "Marshals", "#33353b", "#d6b25e"),
    ("West", "South", "New Orleans", "Krewe", "#7b3fa0", "#f1d06b"),
    ("West", "Mountain", "Denver", "Summits", "#e06a1b", "#203a5f"),
    ("West", "Mountain", "Utah", "Stingers", "#e2b007", "#1f1f24"),
    ("West", "Mountain", "Phoenix", "Scorpions", "#9d1f45", "#f0c9a0"),
    ("West", "Mountain", "Las Vegas", "Rollers", "#1a1a1d", "#d4d7dc"),
    ("West", "Pacific", "Los Angeles", "Condors", "#17479e", "#f3c11b"),
    ("West", "Pacific", "San Diego", "Breakers", "#4fb0dc", "#1d2f4f"),
    ("West", "Pacific", "Oakland", "Redwoods", "#8b3a2b", "#e6e2d6"),
    ("West", "Pacific", "Seattle", "Orcas", "#1f2a44", "#8fd0c8"),
)

FIRST = """Aaron Abram Adrian Alonzo Amari Andre Anton Arlo Asher Atticus Augustin Barrett Beau Bennett Blaise Boone Braylen
Brennan Bronson Byron Caleb Calvin Camden Cassius Cedric Chance Clayton Colton Conrad Cormac Corbin Cortez Cyrus Dalton Damari
Dante Darius Darnell Dashiell Davion Deacon Declan Demetrius Denzel Desmond Devonte Dominic Donovan Dorian Eamon Easton Eli
Elias Emeka Emmett Enzo Errol Ezekiel Fabian Felix Finn Franklin Gideon Graham Griffin Gunnar Hakeem Harlan Hector Hollis Hugo
Ignacio Imani Isaac Isaiah Ivan Jabari Jalen Jamal Jarrett Javier Jaxon Jerome Jonah Jorge Josiah Julius Kade Kahlil Kareem
Keanu Keenan Kelvin Kendrick Khalil Kobe Kofi Lamar Landon Lennox Leon Levi Lionel Lorenzo Lucius Luther Magnus Malachi Malik
Marcel Marcus Mateo Maurice Maxwell Micah Miles Moses Nasir Nehemiah Nico Nolan Obinna Omar Orlando Oscar Otis Owen Percy
Pierce Quentin Quincy Rafael Ramon Rashad Reggie Remy Reuben Rhett Rocco Roland Roman Rory Rufus Salim Samson Santiago Sawyer
Sebastian Silas Simeon Solomon Stefan Sterling Tariq Tavon Terrell Theo Thaddeus Tobias Trent Trevon Tristan Tyrell Ulysses
Vaughn Vernon Victor Vince Walker Warren Wendell Weston Wyatt Xavier Yusuf Zachary Zaire Zeke""".split()
LAST = """Abara Achebe Ackerman Adeyemi Alcott Amadi Ambrose Applewhite Arceneaux Ashby Atwater Babin Baptiste Barlowe Bassey
Battle Beckford Bellamy Benoit Birdsong Blackwood Blaylock Boateng Bolling Bostick Boudreaux Bouchard Brackett Braithwaite
Branscomb Breaux Bridgeforth Broadnax Broussard Buckner Burrell Cabrera Calloway Cannady Cardenas Carrington Castellano Chavis
Cheatham Clemmons Coffey Colquitt Comeaux Coppage Covington Crenshaw Crutcher Culpepper Dandridge Darby Deveraux Dillard
Dockery Dorsett Drummond Dubois Duckett Eberhardt Echols Edmonson Egwu Eldridge Ellison Emanuel Escobar Etienne Ezeudu Fairchild
Falgout Farrow Faulkner Fenner Fiedler Fontenot Forsythe Foxworth Fuimaono Gaines Galloway Gantt Garrison Gilliam Glover
Goodwyn Granderson Greenlee Grier Guidry Gunderson Hairston Halloran Hargrove Hathaway Haygood Heffernan Hightower Holcomb
Hollinger Hornsby Huxley Ibekwe Ingram Iverson Jankowski Jeffcoat Jernigan Kalu Kaufusi Kealoha Keeling Kincaid Kirkland
Kowalczyk Laframboise Lanier Latimer Ledbetter Leblanc Lindqvist Lockridge Lofton Lombardi Mabry Macklin Maddox Mahoe Malveaux
Marchetti Marbury Mayweather McAdoo McCaskill McElroy McKinnon Merriweather Middlebrooks Milliner Montague Mosby Mukherjee
Nakamura Neville Nwosu Oakes Obi Odom Ogletree Okafor Okoro Oliphant Onyeama Orozco Osei Ottley Overstreet Paschal Patu Peebles
Pendergrass Pettiford Pinkney Plummer Poindexter Prewitt Pruitt Quarles Quintero Radcliffe Rainey Redding Rembert Renfrow
Rhodes Robichaux Rolle Rountree Ruiz Saavedra Salazar Satterfield Savea Scarborough Sewell Shackelford Sinclair Singletary
Solis Spruill Stallworth Stanfield Stokes Stringer Strickland Swain Talbert Tatum Teague Thibault Threadgill Tolliver Toussaint
Trevino Tuiasosopo Underwood Upshaw Vandermeer Vickers Villanueva Wadley Waddell Wakefield Westbrook Wetherby Whitlock Wickham
Wilkerson Winfrey Wooten Yarbrough Yeldon Zamora Zeigler""".split()


def name_maker(rng: random.Random):
    """Nobody in a league shares a full name."""
    used: set[str] = set()

    def make() -> str:
        while True:
            name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
            if name not in used:
                used.add(name)
                return name
    return make
