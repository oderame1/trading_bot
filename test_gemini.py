import google.generativeai as genai
import os

# Read Gemini API key from environment for safety
API_KEY = os.environ.get('GEMINI_API_KEY', '')
if not API_KEY:
    print("No GEMINI_API_KEY found in environment. Set GEMINI_API_KEY to run this test.")
    raise SystemExit(1)

print(f"Configuring with key: {API_KEY[:5]}...")
genai.configure(api_key=API_KEY)

print("Listing available models...")
try:
    for m in genai.list_models():
        if 'generateContent' in m.supported_generation_methods:
            print(f"- {m.name}")
            
    print("\nTesting 'gemini-flash-latest'...")
    model = genai.GenerativeModel('gemini-flash-latest')
    response = model.generate_content("Hello")
    print(f"Success! Response: {response.text}")

except Exception as e:
    print(f"\n❌ Error: {e}")
