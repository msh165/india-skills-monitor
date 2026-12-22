"""
Turn Naukri's location text into work mode, cities and states.

    "Hybrid - Noida, Pune, Mumbai (All Areas)"
        -> work mode "Hybrid", cities ["Noida", "Pune", "Mumbai"],
           states ["Uttar Pradesh", "Maharashtra"]
"""

import re

# City -> state. Add cities here or in MORE_CITIES when the pipeline reports unknown ones.
CITY_TO_STATE = {
    # Delhi NCR
    "Delhi": "Delhi", "New Delhi": "Delhi", "Delhi NCR": "Delhi",
    "Noida": "Uttar Pradesh", "Greater Noida": "Uttar Pradesh", "Ghaziabad": "Uttar Pradesh",
    "Gurugram": "Haryana", "Gurgaon": "Haryana", "Faridabad": "Haryana",
    # Karnataka
    "Bengaluru": "Karnataka", "Bangalore": "Karnataka", "Bangalore Rural": "Karnataka",
    "Mysuru": "Karnataka", "Mysore": "Karnataka", "Mangaluru": "Karnataka", "Mangalore": "Karnataka",
    "Hubli": "Karnataka",
    # Maharashtra
    "Mumbai": "Maharashtra", "Navi Mumbai": "Maharashtra", "Thane": "Maharashtra",
    "Pune": "Maharashtra", "Nagpur": "Maharashtra", "Nashik": "Maharashtra",
    # Telangana / Andhra Pradesh
    "Hyderabad": "Telangana", "Secunderabad": "Telangana", "Warangal": "Telangana",
    "Visakhapatnam": "Andhra Pradesh", "Vijayawada": "Andhra Pradesh",
    # Tamil Nadu
    "Chennai": "Tamil Nadu", "Coimbatore": "Tamil Nadu", "Madurai": "Tamil Nadu",
    "Tiruchirappalli": "Tamil Nadu",
    # Kerala
    "Kochi": "Kerala", "Cochin": "Kerala", "Thiruvananthapuram": "Kerala",
    "Trivandrum": "Kerala", "Kozhikode": "Kerala",
    # Others
    "Kolkata": "West Bengal", "Ahmedabad": "Gujarat", "Gandhinagar": "Gujarat",
    "Vadodara": "Gujarat", "Surat": "Gujarat", "Jaipur": "Rajasthan", "Udaipur": "Rajasthan",
    "Indore": "Madhya Pradesh", "Bhopal": "Madhya Pradesh", "Lucknow": "Uttar Pradesh",
    "Kanpur": "Uttar Pradesh", "Chandigarh": "Chandigarh", "Mohali": "Punjab",
    "Ludhiana": "Punjab", "Bhubaneswar": "Odisha", "Patna": "Bihar", "Guwahati": "Assam",
    "Dehradun": "Uttarakhand", "Goa": "Goa", "Panaji": "Goa", "Ranchi": "Jharkhand",
    "Raipur": "Chhattisgarh",
}

# Smaller places, grouped by state. Names shared by places in several states
# (Nagar, Una, Bilaspur, ...) are left out on purpose, so they stay "Unknown".
MORE_CITIES = {
    "Andhra Pradesh": "Tirupati, Kurnool, Anantapur, Guntur, Kakinada, Krishna, Tada, East Godavari, Nellore, "
                      "Prakasam, Sullurpeta, Bapulapadu, Srikakulam, Rajamahendravaram, Vuyyuru, Bapatla, "
                      "Vizianagaram, Kadapa, Chittoor, Sri City, Tenali, Hindupur, Nandyal, Naidupet, Gudivada",
    "Arunachal Pradesh": "Naharlagun, Lower Dibang Valley",
    "Assam": "Silchar, Kamrup, Golaghat",
    "Bihar": "Bhagalpur, Gaya, Purnia, Jehanabad, Chapra, Bihar sharif, Darbhanga, Munger, Muzaffarpur, "
             "Bettiah, Samastipur, Siwan, Madhubani, Saharsa, Kishanganj",
    "Chhattisgarh": "Durg, Bhilai, Korba, Raigarh, Dhamtari",
    "Dadra and Nagar Haveli and Daman and Diu": "Daman & Diu, Dadra & Nagar Haveli, Silvassa, Daman",
    "Delhi": "Uttam Nagar East, mundka Delhi",
    "Goa": "North Goa, South Goa, Canacona, Pernem",
    "Gujarat": "Rajkot, Vapi, Valsad, Dahej, Bharuch, Jhagadia, Jamnagar, Umbergaon, Navsari, Palsana, "
               "Ankleshwar, Kamrej, Olpad, Hazira, Bardoli, Mundra, Savli, Junagadh, Kadi, Mahesana, Mehsana, "
               "Bhavnagar, Panch Mahals, Godhra, Balasinor, Jambusar, Visnagar, Kheda, Surendranagar, kachchh, "
               "Bhuj, Gandhidham, Amreli, Nadiad, Porbandar, Dholka, Bavla, Kalol, Halol, Anjar, Morbi, Anand, Sanand",
    "Haryana": "Sonipat, Panipat, Panchkula, Palwal, Rohtak, Manesar, Ambala, Hisar, Yamunanagar, Karnal, "
               "Fatehabad, Rewari, Bahadurgarh, Dharuhera, Pataudi, Kurukshetra, Bawal, Jhajjar, Nuh, Samalkha, "
               "Jind, Ballabhgarh, Sohna, Kaithal, Narwana, Narnaul, Kalka",
    "Himachal Pradesh": "Baddi, Shimla, Mandi, Paonta Sahib, Chamba, Solan, Kullu",
    "Jammu and Kashmir": "Jammu, Srinagar, Samba",
    "Jharkhand": "Jamshedpur, Hazaribag, Kodarma, Markacho, Giridih, Bokaro, Chatra, Patratu",
    "Karnataka": "Madikeri, Tumakuru, Sirsi, Nelamangala, Hubballi, Shivamogga, Chikmagalur, Bidar, Kalburagi, "
                 "Ballari, Bellary, Kolar, Davanagere, Belagavi, Malur, Hassan, Uttara Kannada, Bagalkot, Hosapete, "
                 "Kodagu, Dharwad, Karwar, Raichur, Udupi, Dod Ballapur, Hosakote, Ramanagara, Gadag, Haveri",
    "Kerala": "Ernakulam, Thrissur, Malappuram, Kannur, Kollam, Palakkad, Pathanamthitta, Aluva, Alleppey, "
              "Kottayam, Cherthala, Thalassery, Kodungallur, Wayanad, Kasaragod, Taliparamba, Nilambur, Tirur, "
              "Perinthalmanna, Sulthanbathery",
    "Madhya Pradesh": "Ujjain, Gwalior, Sagar, Ratlam, Jabalpur, Pithampur, Seoni, Shivpuri, Dhar, Itarsi, "
                      "Raisen, Narsimhapur, Gadarwara, Khargone, Sehore, Khandwa, Dewas, Guna, Damoh, Mhow, "
                      "Chhatarpur, Narmadapuram",
    "Maharashtra": "Mumbai Suburban, Pimpri-Chinchwad, Chhatrapati Sambhajinagar, Bhiwandi, Sangli, Jalgaon, "
                   "Vasai, Boisar, Talegaon-Dabhade, Goregaon, Panvel, Raigad, Dombivli, Virar, Pachora, "
                   "Sangamner, Lonavala, Nandurbar, Palghar, Ahilyanagar, Ahmednagar, Satara, Chandrapur, Kalyan, "
                   "Chakan Pune, Hinganghat, Wardha, Baner, Alibag, Bhayandar, Bandra, Andheri, Malad, Amravati, "
                   "Pandharpur, Dhule, Karjat, Ulhasnagar, Ambarnath, Latur, Ratnagiri, Khopoli, Beed, Washim, "
                   "Kolhapur, Hingoli, Solapur, Lavasa, Daund, Waluj",
    "Manipur": "Imphal, Senapati",
    "Meghalaya": "East Khasi Hills, Shillong",
    "Mizoram": "Aizawl",
    "Nagaland": "Dimapur, Kohima",
    "Odisha": "Cuttack, Jharsuguda, Balasore, Khordha, Berhampur, Rourkela, Paradeep, Kendujhar, Bhadrak, "
              "Sambalpur, Baripada, Mayurbhanj, Barbil, Rayagada, Angul, Ganjam, Kalahandi, Kendrapara, "
              "Sundargarh, Sundergarh, Jajpur, Puri",
    "Puducherry": "Pondicherry",
    "Punjab": "Jalandhar, Zirakpur, Amritsar, Patiala, Dera Bassi, Bathinda, Malerkotla, Pathankot, Phagwara, "
              "Rajpura, Sangrur, Abohar, Malout, Kharar, Batala, Kotkapura",
    "Rajasthan": "Bhiwadi, Jodhpur, Kota, Alwar, Sikar, Bikaner, Ajmer, Bharatpur, Churu, Sriganganagar, Behror, "
                 "Bhilwara, Neemrana, Barmer, Kishangarh, Nawalgarh, Pilani, Chittaurgarh, Banswara, Jhunjhunun, "
                 "Hanumangarh, Kotputli, Dausa, Jaisalmer, Beawar, Bundi, Jhalawar",
    "Sikkim": "Gangtok",
    "Tamil Nadu": "Hosur, Sriperumbudur, Salem, Tirunelveli, Tiruppur, Thoothukudi, Erode, Ambattur, Nagercoil, "
                  "Dindigul, Perambalur, Kanniyakumari, Kanyakumari, Karur, Kanchipuram, Ranipet, Thiruvarur, "
                  "Chidambaram, Tiruvannamalai, Attur, Chengalpattu, Cuddalore, Kovilpatti, Thiruvallur, Oragadam, "
                  "Vellore, Thanjavur, Palladam, Tambaram, Dharmapuri, Viluppuram, Nagapattinam, Mayiladuthurai, "
                  "Rajapalayam, Krishnagiri, Theni, Ooty, Sivakasi, Avadi, Trichy, Namakkal, Tenkasi, Poonamallee",
    "Telangana": "Karimnagar, Shamshabad, Sangareddy, Rangareddy, Adilabad, Rajanna Sircilla, Khammam, "
                 "Mahabubnagar, Ameerpet, Patancheruvu, Nizamabad, Siddipet, Nalgonda, Suryapet, Mancherial",
    "Tripura": "Agartala",
    "Uttar Pradesh": "Agra, Varanasi, Meerut, Jewar, Mathura, Saharanpur, Bareilly, Gautam Buddha Nagar, Dadri, "
                     "Aligarh, Gorakhpur, Prayagraj, Bulandshahr, Muzaffarnagar, Hapur, Shamli, Jaunpur, Mirzapur, "
                     "Moradabad, Vrindavan, Basti, Modinagar, Muradnagar, Ballia, Pilibhit, Bhadohi, Gonda, "
                     "Azamgarh, Kanpur Nagar, Jhansi, Mainpuri, Kasganj",
    "Uttarakhand": "Rudrapur, Rishikesh, Haldwani, Pantnagar, Roorkee, Lansdowne, Haridwar, Kashipur, Sitarganj, "
                   "Uttarkashi, Rudraprayag, Gadarpur",
    "West Bengal": "Howrah, Siliguri, Durgapur, Asansol, Purulia, Alipurduar, Jalpaiguri, Kalna, jiaganj, "
                   "North Dum Dum, South Dum Dum, Raniganj, Bankura, Dankuni, Jhargram, Malda, Nabadwip, "
                   "Murshidabad, Kharagpur, Bardhaman, Arambag, All Over West Bengal",
}

# Lowercase lookup used by the parser. Some ads give only the state ("Karnataka").
STATE_LOOKUP = {city.lower(): state for city, state in CITY_TO_STATE.items()}
for _state, _cities in MORE_CITIES.items():
    STATE_LOOKUP[_state.lower()] = _state
    STATE_LOOKUP.update({city.lower(): _state for city in _cities.split(", ")})
STATE_LOOKUP.update({state.lower(): state for state in CITY_TO_STATE.values()})

REMOTE = "Remote"


def parse_location(text):
    """Return (work_mode, cities, states) for one Naukri location string."""
    text = str(text or "").strip()

    work_mode = "On-site"
    if text.lower().startswith("hybrid"):
        work_mode = "Hybrid"
        text = re.sub(r"^hybrid\s*-\s*", "", text, flags=re.IGNORECASE)
    if text.lower() == "remote":
        return REMOTE, [], []
    if text.lower() == "hybrid":      # no city given
        return work_mode, [], []
    if not text:
        return "Not stated", [], []

    cities = [clean_city(part) for part in text.split(",")]
    cities = [city for city in cities if city]
    states = []
    for city in cities:
        state = STATE_LOOKUP.get(city.lower())
        if state and state not in states:
            states.append(state)
    return work_mode, cities, states


def clean_city(name):
    """'Mumbai (All Areas)' -> 'Mumbai', 'Bengaluru(JP Nagar)' -> 'Bengaluru',
    'Delhi / NCR' -> 'Delhi NCR'"""
    name = re.sub(r"\(.*?\)", "", name)              # drop "(All Areas)", "(JP Nagar)"
    name = name.replace("/", " ")
    return " ".join(name.split())
