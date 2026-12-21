import urllib.request
import json
import os
import zipfile
import subprocess
import sys

DEST_DIR = r"E:\Antigravity\HomeAssistant\vm"
os.makedirs(DEST_DIR, exist_ok=True)

VBOX_MANAGE = r"C:\Program Files\Oracle\VirtualBox\VBoxManage.exe"
VM_NAME = "HomeAssistant-OS"
VERSION = "18.4"
FILENAME = f"haos_ova-{VERSION}.vdi.zip"
DOWNLOAD_URL = f"https://github.com/home-assistant/operating-system/releases/download/{VERSION}/{FILENAME}"
ZIP_PATH = os.path.join(DEST_DIR, FILENAME)
VDI_PATH = os.path.join(DEST_DIR, f"haos_ova-{VERSION}.vdi")

print(f"Target: {FILENAME}")
print(f"Destination: {DEST_DIR}")

# Step 1: Download if not exists
if not os.path.exists(VDI_PATH):
    if not os.path.exists(ZIP_PATH):
        print(f"Downloading {DOWNLOAD_URL}...")
        def reporthook(blocknum, blocksize, totalsize):
            readsofar = blocknum * blocksize
            if totalsize > 0:
                percent = readsofar * 100 / totalsize
                if blocknum % 1000 == 0 or readsofar >= totalsize:
                    print(f"  Downloaded {readsofar / 1024**2:.1f} MB / {totalsize / 1024**2:.1f} MB ({percent:.1f}%)")
        urllib.request.urlretrieve(DOWNLOAD_URL, ZIP_PATH, reporthook)
        print("Download complete!")

    print(f"Extracting {ZIP_PATH}...")
    with zipfile.ZipFile(ZIP_PATH, 'r') as zip_ref:
        zip_ref.extractall(DEST_DIR)
    print("Extraction complete!")
else:
    print(f"VDI file already exists: {VDI_PATH}")

# Step 2: Check if VM already exists
check_vms = subprocess.run([VBOX_MANAGE, "list", "vms"], capture_output=True, text=True)
if f'"{VM_NAME}"' in check_vms.stdout:
    print(f"VM '{VM_NAME}' already exists.")
else:
    print(f"Creating VM '{VM_NAME}'...")
    # Create VM
    subprocess.run([VBOX_MANAGE, "createvm", "--name", VM_NAME, "--ostype", "Linux_64", "--register"], check=True)
    # Configure VM
    subprocess.run([VBOX_MANAGE, "modifyvm", VM_NAME, 
                    "--memory", "4096", 
                    "--cpus", "2", 
                    "--firmware", "efi64", 
                    "--nic1", "bridged", 
                    "--bridgeadapter1", "Realtek PCIe GBE Family Controller",
                    "--audio", "none",
                    "--boot1", "disk",
                    "--graphicscontroller", "vmsvga"], check=True)
    # Add Storage Controller
    subprocess.run([VBOX_MANAGE, "storagectl", VM_NAME, "--name", "SATA", "--add", "sata", "--controller", "IntelAHCI"], check=True)
    # Attach Disk
    subprocess.run([VBOX_MANAGE, "storageattach", VM_NAME, "--storagectl", "SATA", "--port", "0", "--device", "0", "--type", "hdd", "--medium", VDI_PATH], check=True)
    print(f"VM '{VM_NAME}' successfully configured!")

print("All setup steps completed successfully!")
