
Installation guide:

Install python 3.11
Python has to be <3.12
PS C:\Users\Ugur> python --version
Python 3.11.9
https://www.python.org/downloads/release/python-3119/

Install node.js for windows, using docker with npm
https://nodejs.org/en/download
PS C:\Users\Ugur> npm -v
10.8.1

Install java version 8
https://www.java.com/en/download/manual.jsp
PS C:\Users\Ugur> java -version
openjdk version "1.8.0_472"
OpenJDK Runtime Environment Corretto-8.472.08.1 (build 1.8.0_472-b08)
OpenJDK 64-Bit Server VM Corretto-8.472.08.1 (build 25.472-b08, mixed mode)


Frontend Setup Steps

Open a new terminal and navigate to the frontend folder:

On Windows

Go to https://nodejs.org

Download LTS version

Run the installer
✔️ Make sure “npm” is checked

Verify:

node -v
npm -v

cd frontend


Install frontend dependencies:

npm install

make sure to check to add it to path, environment variables, while installing


This will create a node_modules/ folder.

Start the frontend development server:

npm run dev



backend setup steps



 Verify Python 3.11 is Available
py -3.11 --version

if not, install python 3.11 (I used 3.11.9)
make sure to check to add it to path, environment variables, while installing

Use the py launcher to create a venv specifically with Python 3.11:
py -3.11 -m venv venv
This creates a venv folder using Python 3.11.

venv\Scripts\activate

You should now see `(venv)` at the beginning of your command prompt line, like:
```
(venv) C:\Users\YourName\Desktop\bpmn-simulator>

Step 5: Verify You're Using Python 3.11
python --version
It should show Python 3.11.x now (not 3.13).





Step 8: Install Dependencies
Make sure you see (venv) in your command prompt, then run:
python -m pip install --upgrade pip
Wait for it to finish, then:
pip install -r requirements.txt
⏳ This will take 5-10 minutes. You'll see lots of text scrolling. Wait until you see the command prompt again.

Step 9: Start the Backend
python app.py
```

You should see:
```
Running with Python 3.11...
 * Serving Flask app 'app'
 * Debug mode: on
 * Running on http://127.0.0.1:5000
✅ Backend is running! Keep this Command Prompt window open.

turn debug mode on in app.py
    app.run(host="0.0.0.0", port=5000, debug=True)

Open Command Prompt
cd Desktop\bpmn-simulator
venv\Scripts\activate
python app.py





docker 
run docker desktop

docker compose -f docker-compose.yml --env-file .env up -d --build


docker save -o ../docker_prebuilt/bps_sensitivity_analysis_backend_image.tar BPS_sensitivity_analysis_backend_image:latest

docker save -o ../docker_prebuilt/bps_sensitivity_analysis_frontend_image.tar BPS_sensitivity_analysis_frontend_image:latest


Copy these files to the other laptop (USB / local transfer):
bps_sensitivity_analysis_backend_image.tar 
bps_sensitivity_analysis_frontend_image.tar 
docker-compose.yml
.env (optional, but useful)

C) Load images on the other laptop
docker load -i bps_sensitivity_analysis_backend_image.tar 
docker load -i bps_sensitivity_analysis_frontend_image.tar 


mkdir -p output

Then on the other laptop:
docker compose -f docker-compose.bind.yml --env-file .env up
docker compose -f docker-compose.bind.yml --env-file .env up -d



after saving the images to local, save them at dockerhub

