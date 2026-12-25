import os
import subprocess
import sys

here = os.path.dirname(os.path.abspath(__file__))
program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
dotnet = os.path.join(program_files, "dotnet", "dotnet.exe")
if not os.path.isfile(dotnet):
    dotnet = "dotnet"

dll = os.path.join(here, "bin", "LadDiffGui", "SyntecLadDiffGui.dll")
flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
process = subprocess.Popen([dotnet, dll, *sys.argv[1:]], creationflags=flags)
raise SystemExit(process.wait())
