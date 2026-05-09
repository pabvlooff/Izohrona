import subprocess

input_file = r"C:\Users\pletu\Downloads\moscow.osm.pbf"
output_file = r"C:\Documents\Kursovai\moscow.osm.pbf"
osmium_path = r"C:\Documents\osmium\build\build\osmium.exe"

cmd = [
    osmium_path,
    "tags-filter",
    input_file,
    "n/railway=station",     
    "n/station=subway",      
    "w/railway=subway",      
    "r/route=subway",        
    "--overwrite",
    "-o", output_file
]

subprocess.run(cmd)
