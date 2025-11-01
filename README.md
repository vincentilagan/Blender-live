# 🌀 Blender-Live
![Banner](banner.jpg)

### Real-time phone camera streaming inside Blender  
Created by **Vincent Ilagan** • 2025 Edition

---

## ✨ Overview
**Blender-Live** connects your phone camera directly to Blender.  
It brings a live video feed, real-time chroma key (green-screen removal), gyro camera tracking, and lens-focal presets — all in one simple sidebar panel.

The system uses a secure HTTPS bridge (`kweencam_server.py`) so you can stream safely over Wi-Fi with your own local certificate.

---

##  Features
-  Live phone or webcam video (up to 4K)
-  Real-time chroma key background removal
-  Gyroscope tracking that rotates your Blender camera
-  Auto-projected plane — feed aligns perfectly with the camera frame
-  Focal presets (0.5× / 1× / 2×)
-  Fully self-hosted — works offline on your LAN

---



## Installation Guide

### Install Add-on in Blender
1. Open **Blender → Edit → Preferences → Add-ons**
2. Click **Install...**
3. Choose the file `Blender-live.py`
4. Enable the checkbox beside **Blender-Live**
5. Press `N` in 3D View → open the sidebar → click the **Blender-Live** tab

---

##  Setting up your Phone and HTTPS Certificate

Blender-Live communicates with your phone through HTTPS, so both your Mac and phone need to trust the same local certificate.

### Step 1 — Create local SSL certificate
In Terminal on macOS:
```bash
brew install mkcert
mkcert -install
mkcert 192.168.x.x localhost 127.0.0.1
```
This creates:
```
192.168.x.x+3.pem
192.168.x.x+3-key.pem
```
Keep both files in the same folder as your `kweencam_server.py`.

---

### Step 2 — Find and copy your CA file
```bash
mkcert -CAROOT
open "$(mkcert -CAROOT)"
```
Inside that folder, locate `rootCA.pem`.

Copy `rootCA.pem` to your **phone** using AirDrop, email, or USB.

---

### Step 3 — Install certificate on Android
1. On your phone, go to **Settings → Security → Encryption & credentials**
2. Tap **Install a certificate → CA certificate**
3. Select the `rootCA.pem` you copied  
4. Confirm installation

Now your phone will trust the local HTTPS server.

---

##  Running the KweenCam Server

On your Mac:
```bash
python3 kweencam_server.py
```
If successful, you’ll see:
```
Running on https://192.168.100.xxx:8000
```

Then, on your phone’s browser, visit:
```
https://192.168.100.xxx:8000
```
You should see your **live camera feed**.

---

##  Using Blender-Live

###  1. Live Feed Panel
![Screenshot 1](screenshot-1.png)

| Control | Description |
|----------|-------------|
| **Snapshot URL** | Enter your phone feed: `https://192.168.100.xxx:8000/snapshot.jpg` |
| **FPS / Timeout** | Controls refresh rate and response timeout |
| **Skip Verify** | Lets Blender accept your self-signed certificate |
| **Create Plane** | Automatically creates a plane when you start |
| **Start Live / Stop Live** | Starts or stops the live feed connection |

When you press **Start Live**, a plane appears in front of your camera.  
It automatically scales and locks to match your camera’s FOV, making the feed appear like a real rear-projection background.

---

###  2. Chroma Key Section

| Setting | Purpose |
|----------|----------|
| **Key Color** | The color to remove (default: green) |
| **Threshold** | How aggressively the color is removed |
| **Smooth** | Blends the keyed edges for a softer cut |
| **Spill Reduce** | Reduces color bleed from green lighting |

Perfect for blending your phone video background into 3D environments.

---

###  3. Gyro → Camera
![Screenshot 2](screenshot-2.png)

| Control | Description |
|----------|-------------|
| **Pose URL** | Use: `https://192.168.100.xxx:8000/pose.json` |
| **Hz** | How often Blender updates motion data |
| **Smooth** | Stabilizes the rotation updates |
| **Start Tracking / Stop Tracking** | Enables or disables gyro sync |
| **Calibrate (Zero)** | Resets current orientation as neutral |

This feature links your phone’s gyroscope to your Blender camera — move your phone and the Blender camera follows your hand.

---

###  4. Focal Match Presets
| Button | Lens Equivalent |
|---------|-----------------|
| **0.5×** | Ultra-wide (≈13 mm) |
| **1×** | Normal (≈26 mm) |
| **2×** | Telephoto (≈52 mm) |

These quickly match Blender’s camera lens to your phone’s lens view.

---

##  Projection Mode

When “Start Live” is pressed:
- A plane is created and parented to the camera  
- Automatically scaled to your camera’s aspect ratio  
- Positioned exactly 1 m in front of the lens  
- Updates live with your phone feed  

Press **Numpad 0** to switch to **Camera View** — you’ll see the live feed projected correctly behind your 3D scene.

---

## ⚙ Troubleshooting

| Issue | Fix |
|-------|-----|
| Plane is black | Make sure the server is running and the URL is correct |
| HTTPS error on phone | Confirm that `rootCA.pem` is installed |
| No camera movement | Ensure `pose.json` URL is set and phone motion is enabled |
| Plane disappears | Go to Camera View (`Numpad 0`) or re-start Live |
| Feed delayed | Lower the FPS value in Blender |

---

##  Tips
- Always use your **local IP address**, not `localhost`, for mobile streaming.  
- If your camera is mirrored, rotate the plane 180° around Z.  
- Keep your phone on the same Wi-Fi network as your Mac.

---

##  Credits
Built by me :D  
for creative real-time production workflows and camera tracking tests.  

© 2025 Blender-Live Project — All rights reserved.
