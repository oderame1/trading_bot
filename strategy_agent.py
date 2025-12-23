"""
AI Strategy Agent
Handles interaction with LLM to analyze and generate trading strategies
Supports multiple AI providers with automatic fallback:
- Groq (FREE) - 30 req/min, 14,400/day - NO CREDIT CARD NEEDED ⭐ RECOMMENDED
- Hugging Face (FREE) - Generous free tier
- Gemini (Google) - Free tier: 20 requests/day
- OpenAI/ChatGPT - $5 free credits for new users, then ~$0.0015/1K tokens (gpt-3.5-turbo)
"""
import os
import json
import re
import requests

# ============================================
# CONFIGURATION (from environment variables)
# ============================================
# Load environment variables
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # dotenv is optional

# Get API keys from environment variables (secure method)
# No hardcoded fallbacks - keys must be set in .env file
GEMINI_API_KEY = os.getenv('GEMINI_API_KEY', "")
OPENAI_API_KEY = os.getenv('OPENAI_API_KEY', "")
GROQ_API_KEY = os.getenv('GROQ_API_KEY', "")
HUGGINGFACE_API_KEY = os.getenv('HUGGINGFACE_API_KEY', "")  # Optional

# Warn if using hardcoded keys (check if env vars were set)
if os.getenv('GEMINI_API_KEY') is None:
    print("⚠ Using hardcoded Gemini API key (set GEMINI_API_KEY env var for security)")
if os.getenv('OPENAI_API_KEY') is None:
    print("⚠ Using hardcoded OpenAI API key (set OPENAI_API_KEY env var for security)")
if os.getenv('GROQ_API_KEY') is None:
    print("⚠ Using hardcoded Groq API key (set GROQ_API_KEY env var for security)")

# Gemini API Key - Get one here: https://aistudio.google.com/app/apikey
# OpenAI API Key - Get one here: https://platform.openai.com/api-keys
# 💡 NEW USERS: Get $5 free credits (expires in 3 months) - enough for thousands of requests!
# Using gpt-3.5-turbo (cheapest model, ~$0.0015 per 1K tokens)
# Groq API Key (FREE) - Get one here: https://console.groq.com/keys
# Free tier: 30 requests/minute, 14,400 requests/day - NO CREDIT CARD NEEDED!
# Hugging Face API Key (FREE) - Get one here: https://huggingface.co/settings/tokens
# Free tier available, no credit card needed

# Preferred provider order: tries in this order until one works
# Options: "groq", "huggingface", "gemini", "openai", or "auto" (tries all in order)
PREFERRED_PROVIDER = "auto"

# ============================================
# LLM CLIENT SETUP
# ============================================
HAS_GENAI = False
HAS_OPENAI = False
HAS_GROQ = False
HAS_HUGGINGFACE = False
genai_model = None
openai_client = None
groq_client = None

# Setup Gemini
try:
    import google.generativeai as genai
    if GEMINI_API_KEY and "YOUR_GEMINI_API_KEY" not in GEMINI_API_KEY:
        genai.configure(api_key=GEMINI_API_KEY)
        genai_model = genai.GenerativeModel('gemini-flash-latest')
        HAS_GENAI = True
        print("✓ Gemini API configured")
except ImportError:
    print("⚠ google-generativeai library not found. Install: pip install google-generativeai")
except Exception as e:
    print(f"⚠ Error configuring Gemini API: {e}")

# Setup OpenAI
try:
    import openai
    if OPENAI_API_KEY and OPENAI_API_KEY.strip():
        openai_client = openai.OpenAI(api_key=OPENAI_API_KEY)
        HAS_OPENAI = True
        print("✓ OpenAI API configured")
    else:
        print("⚠ OpenAI API key not set. Set OPENAI_API_KEY in strategy_agent.py")
except ImportError:
    print("⚠ openai library not found. Install: pip install openai")
except Exception as e:
    print(f"⚠ Error configuring OpenAI API: {e}")

# Setup Groq (FREE - No credit card needed!)
try:
    from groq import Groq
    if GROQ_API_KEY and GROQ_API_KEY.strip():
        groq_client = Groq(api_key=GROQ_API_KEY)
        HAS_GROQ = True
        print("✓ Groq API configured (FREE tier)")
    else:
        print("💡 Groq API key not set. Get FREE key at: https://console.groq.com/keys (No credit card needed!)")
except ImportError:
    print("💡 groq library not found. Install: pip install groq (FREE alternative)")
except Exception as e:
    print(f"⚠ Error configuring Groq API: {e}")

# Setup Hugging Face (Optional, FREE)
try:
    if HUGGINGFACE_API_KEY and HUGGINGFACE_API_KEY.strip():
        HAS_HUGGINGFACE = True
        print("✓ Hugging Face API configured (FREE tier)")
    else:
        print("💡 Hugging Face API key not set (optional, FREE)")
except Exception as e:
    print(f"⚠ Error configuring Hugging Face: {e}")

if not HAS_GENAI and not HAS_OPENAI and not HAS_GROQ and not HAS_HUGGINGFACE:
    print("❌ No AI providers available. Please configure at least one API key.")
    print("💡 RECOMMENDED: Get a FREE Groq API key at https://console.groq.com/keys (No credit card needed!)")

# ============================================
# HELPER FUNCTIONS
# ============================================

def _call_llm(prompt, provider=None):
    """
    Call LLM with automatic fallback.
    Tries providers in order: Groq (FREE) -> Hugging Face (FREE) -> Gemini -> OpenAI
    Returns: (success: bool, response_text: str, error: str)
    """
    if provider is None:
        provider = PREFERRED_PROVIDER
    
    # Define fallback order for "auto" mode (FREE options first!)
    if provider == "auto":
        providers_to_try = []
        if HAS_GROQ:
            providers_to_try.append("groq")
        if HAS_HUGGINGFACE:
            providers_to_try.append("huggingface")
        if HAS_GENAI:
            providers_to_try.append("gemini")
        if HAS_OPENAI:
            providers_to_try.append("openai")
        
        # Try each provider until one works
        for p in providers_to_try:
            success, response, error = _call_llm(prompt, p)
            if success:
                return success, response, error
            else:
                print(f"⚠ {p.capitalize()} failed ({error[:50] if error else 'unknown'}...), trying next...")
        return False, None, "All AI providers failed"
    
    # Try Groq (FREE - Fast and reliable!)
    if provider == "groq" and HAS_GROQ:
        try:
            response = groq_client.chat.completions.create(
                model="llama-3.1-8b-instant",  # Fast and free (updated model name)
                messages=[
                    {"role": "system", "content": "You are a helpful AI assistant that returns JSON responses."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.7
            )
            return True, response.choices[0].message.content, None
        except Exception as e:
            return False, None, str(e)
    
    # Try Hugging Face (FREE)
    if provider == "huggingface" and HAS_HUGGINGFACE:
        try:
            API_URL = "https://api-inference.huggingface.co/models/meta-llama/Meta-Llama-3-8B-Instruct"
            headers = {"Authorization": f"Bearer {HUGGINGFACE_API_KEY}"}
            payload = {
                "inputs": prompt,
                "parameters": {"max_new_tokens": 500, "temperature": 0.7}
            }
            response = requests.post(API_URL, headers=headers, json=payload, timeout=30)
            response.raise_for_status()
            result = response.json()
            if isinstance(result, list) and len(result) > 0:
                return True, result[0].get("generated_text", ""), None
            return False, None, "Unexpected response format"
        except Exception as e:
            return False, None, str(e)
    
    # Try Gemini
    if provider == "gemini" and HAS_GENAI:
        try:
            response = genai_model.generate_content(prompt)
            return True, response.text, None
        except Exception as e:
            return False, None, str(e)
    
    # Try OpenAI
    if provider == "openai" and HAS_OPENAI:
        try:
            # Using gpt-3.5-turbo (cheapest option, ~10x cheaper than gpt-4o-mini)
            # New OpenAI accounts get $5 free credits (expires in 3 months)
            # gpt-3.5-turbo costs ~$0.0015 per 1K tokens (very cheap!)
            response = openai_client.chat.completions.create(
                model="gpt-3.5-turbo",  # Cheapest OpenAI model, still very capable
                messages=[
                    {"role": "system", "content": "You are a helpful AI assistant that returns JSON responses."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.7
            )
            return True, response.choices[0].message.content, None
        except Exception as e:
            return False, None, str(e)
    
    return False, None, f"Provider '{provider}' not available or not configured"

# ============================================
# AGENT FUNCTIONS
# ============================================

def analyze_message(text):
    """
    Analyze incoming user message.
    Returns: (is_strategy, response_text, proposed_logic_summary)
    """
    if not HAS_GENAI and not HAS_OPENAI and not HAS_GROQ and not HAS_HUGGINGFACE:
        return False, "❌ AI features unavailable. Please configure at least one API key in `strategy_agent.py`.\n💡 RECOMMENDED: Get a FREE Groq key at https://console.groq.com/keys (No credit card needed!)", None

    prompt = f"""
    You are a Quantitative Trading Consultant. The user sent this message:
    "{text}"

    Task:
    1. Determine if this message is a proposal for a trading strategy (e.g. "Buy when RSI < 30").
    2. If NO (it's just "hello" or "thanks"), reply conversationally.
    3. If YES:
       - Explain the strategy clearly.
       - Assess risks (be brief but strict).
       - Summarize the logic (e.g. "Buy: RSI < 30, Sell: RSI > 70").
       - End with: "Click 'Activate Strategy' below to proceed."

    Format output as JSON:
    {{
        "is_strategy": true/false,
        "reply": "Your response message to the user",
        "logic_summary": "Short summary of logic or null"
    }}
    """
    
    success, response_text, error = _call_llm(prompt)
    
    if not success:
        return False, f"⚠ AI Analysis Failed: {error}", None
    
    try:
        # Clean the response: remove markdown code blocks, backticks, etc.
        text_resp = response_text.replace('`', '').replace('json', '').strip()
        
        # Remove markdown code block markers
        text_resp = re.sub(r'```[a-z]*\n?', '', text_resp)
        text_resp = re.sub(r'```', '', text_resp)
        
        # Try to extract JSON from the response (handle nested braces)
        json_match = re.search(r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}', text_resp, re.DOTALL)
        if json_match:
            text_resp = json_match.group(0)
        
        # Remove invalid control characters (JSON doesn't allow unescaped control chars)
        # Keep only printable characters and common whitespace (space, newline, tab)
        # Replace control characters (except newline, tab, carriage return) with space
        cleaned = ''.join(char if char.isprintable() or char in '\n\t\r' else ' ' for char in text_resp)
        # Collapse multiple spaces
        cleaned = re.sub(r' +', ' ', cleaned)
        # Remove newlines/tabs inside JSON (they can cause issues)
        cleaned = re.sub(r'[\n\t\r]+', ' ', cleaned)
        
        data = json.loads(cleaned)
        return data.get('is_strategy', False), data.get('reply', "Error parsing API"), data.get('logic_summary')
    except Exception as e:
        print(f"🔍 DEBUG: JSON parse failed, trying regex extraction. Error: {e}")
        # Fallback: try to extract just the values we need using regex
        try:
            is_strategy_match = re.search(r'"is_strategy"\s*:\s*(true|false)', text_resp, re.IGNORECASE)
            reply_match = re.search(r'"reply"\s*:\s*"([^"]*)"', text_resp, re.DOTALL)
            logic_match = re.search(r'"logic_summary"\s*:\s*"([^"]*)"', text_resp, re.DOTALL)
            
            is_strategy = is_strategy_match.group(1).lower() == 'true' if is_strategy_match else False
            reply = reply_match.group(1) if reply_match else "Could not parse AI response"
            logic = logic_match.group(1) if logic_match else None
            
            return is_strategy, reply, logic
        except Exception as e2:
            return False, f"⚠ AI Analysis Failed: Could not parse response. Error: {e}", None


def evaluate_strategy(strategy_text, market_context_str):
    """
    Evaluate market data against a text strategy.
    Returns JSON: {"signal": "BUY"|"SELL"|"HOLD", "confidence": float, "reason": str}
    """
    if not HAS_GENAI and not HAS_OPENAI and not HAS_GROQ and not HAS_HUGGINGFACE:
        return {"signal": "HOLD", "reason": "AI not available"}

    prompt = f"""
    You are a Trading Engine.
    
    Market Context:
    {market_context_str}
    
    Strategy Rules:
    "{strategy_text}"
    
    Task:
    Evaluate the Market Context against the Strategy Rules.
    Decide: BUY, SELL, or HOLD.
    
    Output JSON ONLY:
    {{
        "signal": "BUY" or "SELL" or "HOLD",
        "confidence": 0.0 to 1.0,
        "reason": "Short explanation",
        "sl_pct": 0.01 (optional, default 0.01),
        "tp_pct": 0.02 (optional, default 0.02)
    }}
    """
    
    success, response_text, error = _call_llm(prompt)
    
    if not success:
        print(f"AI Eval Failed: {error}")
        return {"signal": "HOLD", "reason": f"Error: {error}"}
    
    try:
        # Clean the response: remove markdown code blocks, backticks, etc.
        text_resp = response_text.replace('`', '').replace('json', '').strip()
        
        # Remove markdown code block markers
        text_resp = re.sub(r'```[a-z]*\n?', '', text_resp)
        text_resp = re.sub(r'```', '', text_resp)
        
        # Try to extract JSON from the response (handle nested braces)
        json_match = re.search(r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}', text_resp, re.DOTALL)
        if json_match:
            text_resp = json_match.group(0)
        
        # Remove invalid control characters
        cleaned = ''.join(char if char.isprintable() or char in '\n\t\r' else ' ' for char in text_resp)
        cleaned = re.sub(r' +', ' ', cleaned)
        cleaned = re.sub(r'[\n\t\r]+', ' ', cleaned)
        
        return json.loads(cleaned)
    except Exception as e:
        print(f"AI Eval Failed: Could not parse response. Error: {e}")
        # Fallback: try to extract values using regex
        try:
            signal_match = re.search(r'"signal"\s*:\s*"([^"]*)"', text_resp, re.IGNORECASE)
            confidence_match = re.search(r'"confidence"\s*:\s*([\d.]+)', text_resp)
            reason_match = re.search(r'"reason"\s*:\s*"([^"]*)"', text_resp, re.DOTALL)
            
            signal = signal_match.group(1) if signal_match else "HOLD"
            confidence = float(confidence_match.group(1)) if confidence_match else 0.5
            reason = reason_match.group(1) if reason_match else f"Error parsing: {e}"
            
            return {"signal": signal, "confidence": confidence, "reason": reason}
        except Exception as e2:
            return {"signal": "HOLD", "reason": f"Error: {e}"}

def convert_to_pandas_query(strategy_text, allow_complex=False):
    """
    Convert text strategy to Pandas query string or Python code for complex strategies.
    Example: "RSI < 30" -> "(RSI < 30)"
    If allow_complex=True and strategy is complex, returns a dict with 'type': 'code' and 'code': python_code
    """
    if not HAS_GENAI and not HAS_OPENAI and not HAS_GROQ and not HAS_HUGGINGFACE:
        return None
    
    # Define available columns (matching what's actually in the DataFrame)
    available_columns = [
        'close', 'open', 'high', 'low', 'volume',
        'SMA50', 'SMA200',  # For backtest DataFrame
        'SMA_50', 'SMA_200',  # For execute_custom_strategy DataFrame
        'RSI', 'MACD', 'BB_Upper', 'BB_Lower',
        'SMA_10', 'Signal_Line', 'ATR'
    ]
    
    # Column name mappings (common variations to correct names)
    column_mappings = {
        'EMA50': 'SMA50',
        'EMA_50': 'SMA_50',
        'EMA200': 'SMA200',
        'EMA_200': 'SMA_200',
        'SMA50': 'SMA50',  # Keep as is for backtest
        'SMA200': 'SMA200',  # Keep as is for backtest
        'Model_confidence': None,  # Remove - not a DataFrame column
        'Confidence': None,  # Remove - not a DataFrame column
        'model_confidence': None,
        'confidence': None,
    }
    
    # First, try simple query conversion
    prompt = f"""
    Convert this trading strategy into a Pandas DataFrame query string.
    Strategy: "{strategy_text}"
    
    IMPORTANT - Available columns ONLY:
    {', '.join([f"'{c}'" for c in available_columns])}
    
    CRITICAL RULES:
    1. Use ONLY the columns listed above. Do NOT use: Model_confidence, Confidence, EMA50, EMA200, or any other columns.
    2. If the strategy mentions "Model confidence" or "confidence", IGNORE that part - it's not a DataFrame column.
    3. If the strategy mentions "EMA", use "SMA" instead (e.g., EMA50 -> SMA50, EMA200 -> SMA200).
    4. Return ONLY the query string, nothing else. Do NOT wrap in JSON. Do NOT use df['column'] syntax - use just 'column'.
    5. Example: "(RSI < 30) & (close > SMA200)"
    6. Support complex logic: nested parentheses, multiple AND/OR conditions, comparisons.
    7. Examples of complex queries:
       - "(RSI < 30) & (close > SMA200) | (MACD > 0)"
       - "((close > SMA50) & (RSI < 70)) | ((close < SMA200) & (RSI > 30))"
    8. Use column names directly: "close > SMA200" NOT "df['close'] > df['SMA200']"
    9. If the strategy requires Python code (loops, functions, time-based logic), return "COMPLEX".
    
    Strategy to convert: "{strategy_text}"
    """
    
    print(f"DEBUG: Generating query for: '{strategy_text}'")
    success, response_text, error = _call_llm(prompt)
    
    if not success:
        print(f"Query Gen Failed: {error}")
        return None
    
    try:
        print(f"DEBUG: AI Response: {response_text}")
        query = response_text.replace('`', '').strip()
        # Remove markdown code blocks if present
        query = re.sub(r'```[a-z]*\n?', '', query).strip()
        
        # Check if response is JSON and extract query field
        # Try to find JSON object first (might be embedded in text)
        json_match = re.search(r'\{[^{}]*"query"[^{}]*\}', query, re.DOTALL)
        if json_match:
            try:
                json_data = json.loads(json_match.group(0))
                if isinstance(json_data, dict) and 'query' in json_data:
                    query = json_data['query']
                    print(f"DEBUG: Extracted query from JSON: {query}")
            except:
                pass  # JSON parse failed, continue with original
        
        # Also try parsing the whole response as JSON (handle nested JSON)
        try:
            # Try to extract JSON from the full response
            full_json_match = re.search(r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}', response_text, re.DOTALL)
            if full_json_match:
                json_data = json.loads(full_json_match.group(0))
                if isinstance(json_data, dict) and 'query' in json_data:
                    query = json_data['query']
                    print(f"DEBUG: Extracted query from full JSON response: {query}")
        except:
            pass
        
        # Check if query uses operations that require Python code (not query string)
        # These operations can't be used in pandas query() - need Python code
        if '.rolling(' in query or '.shift(' in query or '.mean()' in query or '.std()' in query or '.ewm(' in query:
            print(f"DEBUG: Query uses Python operations (rolling/shift/mean) - NOT SUPPORTED")
            print(f"DEBUG: Strategy requires complex operations that are disabled for safety.")
            print(f"DEBUG: Please simplify the strategy to use only basic column comparisons.")
            return None  # Always return None - complex code execution disabled
        
        # Check if AI says it's complex
        if "COMPLEX" in query.upper() and allow_complex:
            # Generate Python code for complex strategy
            return _generate_complex_strategy_code(strategy_text, available_columns)
        elif "COMPLEX" in query.upper():
            return None
        
        # Fix df['column'] syntax to just 'column' (pandas query doesn't need df[])
        # But only if it's not part of a method call like df['close'].rolling()
        query = re.sub(r"df\['([^']+)'\]", r'\1', query)
        query = re.sub(r'df\["([^"]+)"\]', r'\1', query)
        
        # Remove any remaining explanatory text that might have been included
        # If the query contains explanatory text, extract just the actual query part
        if 'This query' in query or 'translates' in query.lower() or 'strategy' in query.lower() or len(query) > 500:
            # Try to extract just the query part (look for the longest parenthesized expression)
            # This should be the actual query
            query_matches = re.findall(r'\([^()]*(?:\([^()]*(?:\([^()]*(?:\([^()]*\)[^()]*)*\)[^()]*)*\)[^()]*)*\)', query)
            if query_matches:
                # Use the longest match (likely the actual query)
                query = max(query_matches, key=len)
                print(f"DEBUG: Extracted query from explanation text (length: {len(query)})")
        
        # Additional cleanup: Remove any text that's clearly not part of the query
        # Look for patterns that indicate explanatory text
        if ':' in query and ('translates' in query.lower() or 'means' in query.lower() or 'example' in query.lower()):
            # Extract only the part before the colon (usually the query)
            query_parts = query.split(':')
            if len(query_parts) > 1:
                # Take the first part that looks like a query (has parentheses)
                for part in query_parts:
                    if '(' in part and ')' in part:
                        query = part.strip()
                        print(f"DEBUG: Extracted query before colon: {query[:100]}")
                        break
        
        # Clean up the query: remove references to non-existent columns
        # Remove Model_confidence, Confidence, etc.
        # Remove any references to confidence/Model_confidence
        query = re.sub(r'\b(Model_confidence|Confidence|model_confidence|confidence)\s*[><=!]+\s*[\d.]+', '', query)
        query = re.sub(r'[\d.]+\s*[><=!]+\s*(Model_confidence|Confidence|model_confidence|confidence)\b', '', query)
        
        # Remove any standalone words that are clearly not column names (explanatory text)
        # Common words that appear in explanations but aren't columns
        explanation_words = ['Price', 'price', 'sell', 'buy', 'condition', 'rolling', 'down', 'DataFrame', 'being', 
                           'below', 'constituent', 'given', 'shift', 'parts', 'logic', 'strategy', 'rejects', 
                           'query', 'only', 'column', 'difference', 'The', 'with', 'above', 'comparison', 'same', 
                           'This', 'json', 'a', 'pulls', 'to', 'into', 'VWAP', 'closes', 'the', 'for', 'trading', 
                           'df', 'Pandas', 'string', 'EMA', 'applied', 'operator', 'translates', 'broken', 'its']
        for word in explanation_words:
            # Remove if it's a standalone word (not part of a column name or comparison)
            # Only remove if it's not part of a comparison like "close > X"
            query = re.sub(rf'\b{word}\s+', ' ', query)  # Remove word followed by space
            query = re.sub(rf'\s+{word}\b', ' ', query)  # Remove word preceded by space
        
        # Map common column name variations
        for old_name, new_name in column_mappings.items():
            if new_name is None:
                # Remove references to this column
                query = re.sub(rf'\b{old_name}\s*[><=!]+\s*[\d.]+', '', query)
                query = re.sub(rf'[\d.]+\s*[><=!]+\s*{old_name}\b', '', query)
            else:
                # Replace with correct column name
                query = re.sub(rf'\b{old_name}\b', new_name, query)
        
        # Clean up extra operators and parentheses
        query = re.sub(r'&\s*&', '&', query)  # Remove double &
        query = re.sub(r'\|\s*\|', '|', query)  # Remove double |
        query = re.sub(r'\(\s*&', '(', query)  # Remove & after (
        query = re.sub(r'&\s*\)', ')', query)  # Remove & before )
        query = query.strip()
        
        # Final validation: check if query is empty or just operators
        if not query or query in ['&', '|', '()', '(', ')']:
            print(f"DEBUG: Query became empty after cleanup")
            if allow_complex:
                # Try generating Python code instead
                return _generate_complex_strategy_code(strategy_text, available_columns)
            return None
        
        print(f"DEBUG: Cleaned query: {query}")
        return query
    except Exception as e:
        print(f"Query Gen Failed: Could not parse response. Error: {e}")
        if allow_complex:
            return _generate_complex_strategy_code(strategy_text, available_columns)
        return None

def _generate_complex_strategy_code(strategy_text, available_columns):
    """
    Generate Python code for complex strategies that can't be expressed as simple queries.
    Returns dict with 'type': 'code' and 'code': python_code_string
    """
    prompt = f"""
    Convert this trading strategy into Python code that evaluates a pandas DataFrame.
    Strategy: "{strategy_text}"
    
    Available DataFrame columns: {', '.join(available_columns)}
    
    Requirements:
    1. Write a Python function that takes a DataFrame 'df' as input
    2. Return a boolean Series (True/False for each row) indicating if the strategy condition is met
    3. Use ONLY the available columns listed above
    4. Ignore any mentions of "Model confidence" or "Confidence" - these are not DataFrame columns
    5. Map EMA to SMA (EMA50 -> SMA50, EMA200 -> SMA200)
    6. Support complex logic: loops, conditions, time-based comparisons, rolling calculations
    
    Example output format:
    ```python
    def evaluate_strategy(df):
        # Calculate any needed intermediate values
        condition1 = df['RSI'] < 30
        condition2 = df['close'] > df['SMA200']
        # Complex logic here
        result = condition1 & condition2
        return result
    ```
    
    Return ONLY the Python function code, nothing else. No explanations, no markdown, just the code.
    """
    
    print(f"DEBUG: Generating Python code for complex strategy: '{strategy_text}'")
    success, response_text, error = _call_llm(prompt)
    
    if not success:
        print(f"Complex Code Gen Failed: {error}")
        return None
    
    try:
        # Extract Python code from response
        code = response_text.strip()
        # Remove markdown code blocks if present
        code = re.sub(r'```python\n?', '', code)
        code = re.sub(r'```\n?', '', code)
        code = code.strip()
        
        # Validate it looks like Python code
        if 'def ' not in code and 'df[' not in code:
            print(f"DEBUG: Generated code doesn't look valid")
            return None
        
        print(f"DEBUG: Generated Python code (length: {len(code)} chars)")
        return {'type': 'code', 'code': code}
    except Exception as e:
        print(f"Complex Code Gen Failed: Could not parse response. Error: {e}")
        return None

def save_strategy_to_file(code):
    """Save the generated code to strategies/dynamic_strategy.py"""
    # (Kept for legacy support or removal?)
    # We might not need this anymore if purely JSON based.
    path = "strategies/dynamic_strategy.py"
    with open(path, "w") as f:
        f.write("# Dynamic Strategy Generated by AI\n\n")
        f.write(code)
    return True
