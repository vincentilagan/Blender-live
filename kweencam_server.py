# kweencam_server.py — HTTPS live phone → Mac (snapshot + pose)
# pip install flask websockets opencv-python numpy
from flask import Flask, Response, render_template_string, request, jsonify
import cv2, threading, asyncio, numpy as np, ssl, os, websockets

HOST="0.0.0.0"; PORT=8000; WSPORT=8765
CERT="192.168.100.191+3.pem"
KEY ="192.168.100.191+3-key.pem"
# change to your files

app = Flask(__name__)
camera_frame = None
pose_state = {"ts":0.0,"alpha":0.0,"beta":0.0,"gamma":0.0}

HTML = """
<!doctype html><html><head><meta name=viewport content="width=device-width,initial-scale=1">
<title>Blender-Live Sender</title>
<style>html,body{margin:0;background:#000}video{width:100vw;height:100vh;object-fit:cover}</style>
</head><body><video id=v autoplay playsinline muted></video>
<script>
(async()=>{
  const v=document.getElementById('v');
  try{
    const s=await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:"environment"},width:{ideal:3840},height:{ideal:2160}},audio:false});
    v.srcObject=s;
  }catch(e){alert("Camera error: "+e);return}
  const ws=new WebSocket((location.protocol==='https:'?'wss:':'ws:')+'//'+location.hostname+':{{wsport}}');
  ws.binaryType='arraybuffer';
  const c=document.createElement('canvas'),x=c.getContext('2d',{alpha:false});
  let scale={{scale}}, q={{quality}};
  function tick(){
    if(v.videoWidth>0 && ws.readyState===1){
      c.width=Math.floor(v.videoWidth*scale);
      c.height=Math.floor(v.videoHeight*scale);
      x.drawImage(v,0,0,c.width,c.height);
      c.toBlob(b=>{if(b&&ws.readyState===1)ws.send(b)},'image/jpeg',q);
    }
    requestAnimationFrame(tick);
  }
  requestAnimationFrame(tick);
  if(typeof DeviceOrientationEvent!=='undefined'){
    try{ if(DeviceOrientationEvent.requestPermission) await DeviceOrientationEvent.requestPermission(); }catch(e){}
    window.addEventListener('deviceorientation',e=>{
      fetch('/pose',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({alpha:e.alpha||0,beta:e.beta||0,gamma:e.gamma||0,ts:performance.now()})}).catch(()=>{});
    },true);
  }
})();
</script></body></html>
"""

@app.route("/")
def index():
    return render_template_string(HTML, wsport=WSPORT, scale=1.0, quality=0.8)

@app.route("/video")
def video():
    def gen():
        global camera_frame
        import time
        while True:
            f=camera_frame
            if f is None: time.sleep(0.01); continue
            ok,j=cv2.imencode(".jpg",f,[int(cv2.IMWRITE_JPEG_QUALITY),80])
            if ok: yield (b"--frame\r\nContent-Type: image/jpeg\r\n\r\n"+j.tobytes()+b"\r\n")
    return Response(gen(), mimetype="multipart/x-mixed-replace; boundary=frame")

@app.route("/snapshot.jpg")
def snapshot():
    global camera_frame
    if camera_frame is None: return ("",204)
    ok,j=cv2.imencode(".jpg",camera_frame,[int(cv2.IMWRITE_JPEG_QUALITY),85])
    return Response(j.tobytes(), mimetype="image/jpeg")

@app.route("/pose", methods=["POST"])
def pose():
    j = request.get_json(silent=True) or {}
    for k in ("alpha","beta","gamma"):
        if k not in j: return ("bad",400)
    pose_state.update({"alpha":float(j["alpha"]), "beta":float(j["beta"]), "gamma":float(j["gamma"]), "ts":float(j.get("ts",0))})
    return ("ok",200)

@app.route("/pose.json")
def pose_json(): return jsonify(pose_state)

async def recv_frames(ws):
    global camera_frame
    async for message in ws:
        data=np.frombuffer(message,dtype=np.uint8)
        img=cv2.imdecode(data,cv2.IMREAD_COLOR)
        if img is not None: camera_frame=img

async def ws_main(sslctx):
    async with websockets.serve(recv_frames, "0.0.0.0", WSPORT, ssl=sslctx, max_size=2**23):
        await asyncio.Future()

def start_ws(sslctx):
    loop=asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    loop.run_until_complete(ws_main(sslctx))

if __name__=="__main__":
    if not (os.path.exists(CERT) and os.path.exists(KEY)):
        raise FileNotFoundError("Place cert/key PEM files next to this script and update names.")
    sslctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); sslctx.load_cert_chain(CERT, KEY)
    threading.Thread(target=start_ws, args=(sslctx,), daemon=True).start()
    app.run(host=HOST, port=PORT, debug=False, ssl_context=(CERT, KEY))
