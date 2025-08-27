import json
import xml.etree.ElementTree as ET
from xml.dom import minidom

def prettify(elem):
    """Return a pretty-printed XML string for the Element."""
    rough_string = ET.tostring(elem, 'utf-8')
    reparsed = minidom.parseString(rough_string)
    return reparsed.toprettyxml(indent="    ")

# Load JSON data from file
json_file = '../optimization_results_20250823_083618/combined_optimization_results.json'
with open(json_file, 'r') as f:
    data = json.load(f)

# Base vehicle type definitions with fixed attributes
base_vtypes = {
    "rickshawDist": {"vClass": "moped", "length": "2.5", "width": "1.3", "color": "255,165,0", "maxSpeed": "11.11"},
    "motorcycleDist": {"vClass": "motorcycle", "length": "2.0", "width": "1.0", "color": "255,0,0", "maxSpeed": "16.67"},
    "cngDist": {"vClass": "taxi", "length": "3.0", "width": "1.5", "color": "0,0,255", "maxSpeed": "13.89"},
    "carDist": {"vClass": "passenger", "length": "5.0", "width": "1.8", "color": "255,255,0", "maxSpeed": "22.22"},
    "busDist": {"vClass": "bus", "length": "12.0", "width": "2.5", "color": "128,0,128", "maxSpeed": "16.67"},
    "bicycleDist": {"vClass": "bicycle", "length": "1.8", "width": "0.7", "color": "0,255,0"},
    "microbusDist": {"vClass": "hov", "length": "6.0", "width": "2.0", "color": "0,255,255"},
    "truckDist": {"vClass": "truck", "length": "15.0", "width": "2.5", "color": "128,128,128"}
}

# Create vType XML
routes = ET.Element('routes', {
    'xmlns:xsi': 'http://www.w3.org/2001/XMLSchema-instance',
    'xsi:noNamespaceSchemaLocation': 'http://sumo.dlr.de/xsd/routes_file.xsd'
})

for vtype_id, base_attrs in base_vtypes.items():
    if vtype_id in data['best_vehicle_params']:
        # Get parameters from JSON and round to 2 decimals
        params = data['best_vehicle_params'][vtype_id]
        attrs = base_attrs.copy()
        for param, value in params.items():
            attrs[param] = str(round(value, 2))
        ET.SubElement(routes, 'vType', id=vtype_id, **attrs)
    else:
        # Use base attributes for types not in JSON
        ET.SubElement(routes, 'vType', id=vtype_id, **base_attrs)

# Write vType XML to file
with open('vehicle_types.xml', 'w') as f:
    f.write(prettify(routes))

# Create tlLogic XML
tl_logic = ET.Element('tlLogic', {
    'id': '0',
    'type': 'static',
    'programID': '0',
    'offset': '0'
})

tl_params = data['best_tl_params']
phases = [
    (tl_params['ns_green'], "GGgGGGrrGGgGGGrr"),
    (tl_params['ns_yellow'], "GygyyyrrGygyyyrr"),
    (tl_params['ew_green'], "GrGrrrGGGrGrrrGG"),
    (tl_params['ew_yellow'], "GrgrrryyGrgrrryy")
]

for duration, state in phases:
    ET.SubElement(tl_logic, 'phase', duration=str(duration), state=state)

# Write tlLogic XML to file
with open('tl_logic.xml', 'w') as f:
    f.write(prettify(tl_logic))

print("XML files created successfully!")