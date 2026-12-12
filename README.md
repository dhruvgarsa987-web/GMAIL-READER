# Daily Gmail Digest

This app generates a daily summary of your emails based on your preferences.

## Setup

1.  **Install Node.js**: Download and install from [nodejs.org](https://nodejs.org/).
2.  **Install Python Dependencies**:
    ```powershell
    python -m pip install -r requirements.txt
    ```
3.  **Google OAuth Setup**:
    - Go to the [Google Cloud Console](https://console.cloud.google.com/).
    - Create a project and enable the **Gmail API**.
    - Create an **OAuth 2.0 Client ID** (Desktop app type).
    - Download the JSON file and rename it to `client_secret.json`.
    - Place `client_secret.json` in the root folder of this app.
4.  **Configuration**:
    - The app will automatically use a local rule-based summarizer. No Anthropic API key is required.
    - If you have an Anthropic key, you can add it to `.env` to enable AI-powered summaries:
      `ANTHROPIC_API_KEY=your_key_here`

## Running the App

1.  **Start the Backend**:
    ```powershell
    python tools/server.py
    ```
2.  **Start the Frontend**:
    ```powershell
    cd frontend
    npm install
    npm run dev
    ```
3.  **Open the App**: Navigate to the URL shown in the frontend terminal (usually http://localhost:5173).
4.  **Connect Gmail**: When prompted in the UI, follow the OAuth flow to authorize the app to read your email.
