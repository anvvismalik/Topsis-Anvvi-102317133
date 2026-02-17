import os
import re
import io
import json
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders

import pandas as pd
import numpy as np
from flask import Flask, request, render_template_string, jsonify

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max

# ── Email config ──────────────────────────────────────────────────────────────
SMTP_EMAIL = os.getenv("SMTP_EMAIL")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD")

if not SMTP_EMAIL or not SMTP_PASSWORD:
    raise RuntimeError("SMTP_EMAIL and SMTP_PASSWORD must be set as environment variables.")     # ← replace (Gmail App Password)
SMTP_HOST     = "smtp.gmail.com"
SMTP_PORT     = 587

# ── HTML Form ─────────────────────────────────────────────────────────────────
HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>TOPSIS Web Service</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: 'Segoe UI', sans-serif;
    background: #f0f4f8;
    min-height: 100vh;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 24px;
  }
  .card {
    background: white;
    border-radius: 16px;
    box-shadow: 0 4px 24px rgba(0,0,0,0.10);
    padding: 40px 48px;
    width: 100%;
    max-width: 520px;
  }
  h1 { font-size: 26px; font-weight: 700; color: #1a202c; margin-bottom: 4px; }
  .subtitle { color: #718096; font-size: 14px; margin-bottom: 32px; }
  .form-group { margin-bottom: 20px; }
  label { display: block; font-size: 13px; font-weight: 600; color: #4a5568;
          margin-bottom: 6px; letter-spacing: 0.03em; }
  input[type="text"], input[type="email"], input[type="file"] {
    width: 100%; padding: 10px 14px;
    border: 1.5px solid #e2e8f0; border-radius: 8px;
    font-size: 14px; color: #2d3748;
    transition: border-color 0.2s; background: #f7fafc;
  }
  input[type="text"]:focus, input[type="email"]:focus {
    outline: none; border-color: #4299e1; background: white;
  }
  .hint { font-size: 11px; color: #a0aec0; margin-top: 4px; }
  .error-msg { font-size: 12px; color: #e53e3e; margin-top: 4px; display: none; }
  button[type="submit"] {
    width: 100%; padding: 12px;
    background: #e07b00; color: white; border: none;
    border-radius: 8px; font-size: 15px; font-weight: 600;
    cursor: pointer; margin-top: 8px; transition: background 0.2s;
  }
  button[type="submit"]:hover { background: #c96d00; }
  button[type="submit"]:disabled { background: #cbd5e0; cursor: not-allowed; }
  .status-box {
    margin-top: 20px; padding: 14px 18px;
    border-radius: 8px; font-size: 14px; display: none;
  }
  .status-success { background: #f0fff4; border: 1px solid #9ae6b4; color: #276749; }
  .status-error   { background: #fff5f5; border: 1px solid #feb2b2; color: #c53030; }
  .attachments-note {
    margin-top: 12px; padding: 12px 16px;
    background: #ebf8ff; border: 1px solid #bee3f8;
    border-radius: 8px; font-size: 12px; color: #2b6cb0; display: none;
  }
  .spinner {
    display: inline-block; width: 16px; height: 16px;
    border: 2px solid #fff; border-top-color: transparent;
    border-radius: 50%; animation: spin 0.7s linear infinite;
    vertical-align: middle; margin-right: 6px;
  }
  @keyframes spin { to { transform: rotate(360deg); } }
</style>
</head>
<body>
<div class="card">
  <h1>TOPSIS Web Service</h1>
  <p class="subtitle">Upload your data file and receive ranked results + sensitivity dashboard by email.</p>
  <form id="topsisForm" enctype="multipart/form-data">
    <div class="form-group">
      <label>File Name</label>
      <input type="file" name="file" id="fileInput" accept=".csv,.xlsx,.xls" required/>
      <p class="hint">Accepted: .csv, .xlsx, .xls</p>
      <p class="error-msg" id="fileError"></p>
    </div>
    <div class="form-group">
      <label>Weights</label>
      <input type="text" name="weights" id="weightsInput" placeholder="1,1,1,1" required/>
      <p class="hint">Comma-separated positive numbers e.g. 1,1,2,1</p>
      <p class="error-msg" id="weightsError"></p>
    </div>
    <div class="form-group">
      <label>Impacts</label>
      <input type="text" name="impacts" id="impactsInput" placeholder="+,+,-,+" required/>
      <p class="hint">Comma-separated + or - signs e.g. +,+,-,+</p>
      <p class="error-msg" id="impactsError"></p>
    </div>
    <div class="form-group">
      <label>Email Id</label>
      <input type="email" name="email" id="emailInput" placeholder="you@example.com" required/>
      <p class="hint">Results will be sent to this address.</p>
      <p class="error-msg" id="emailError"></p>
    </div>
    <button type="submit" id="submitBtn">Submit</button>
  </form>
  <div class="status-box" id="statusBox"></div>
  <div class="attachments-note" id="attachNote">
    📎 Two files sent:<br>
    &nbsp;&nbsp;• <strong>topsis_result.csv</strong> — ranked results with scores<br>
    &nbsp;&nbsp;• <strong>topsis_sensitivity.html</strong> — open in browser for interactive dashboard
  </div>
</div>
<script>
const form = document.getElementById('topsisForm');
const btn  = document.getElementById('submitBtn');
const box  = document.getElementById('statusBox');
const note = document.getElementById('attachNote');

function showError(id, msg) {
  const el = document.getElementById(id);
  el.textContent = msg;
  el.style.display = msg ? 'block' : 'none';
}

function validateForm() {
  let valid = true;
  const file = document.getElementById('fileInput').files[0];
  if (!file) {
    showError('fileError', 'Please select a file.'); valid = false;
  } else if (!/\.(csv|xlsx|xls)$/i.test(file.name)) {
    showError('fileError', 'Only .csv, .xlsx, .xls files allowed.'); valid = false;
  } else { showError('fileError', ''); }

  const w = document.getElementById('weightsInput').value.trim();
  if (!w) {
    showError('weightsError', 'Weights are required.'); valid = false;
  } else if (!/^[\d.]+(?:,[\d.]+)*$/.test(w)) {
    showError('weightsError', 'Must be comma-separated positive numbers.'); valid = false;
  } else { showError('weightsError', ''); }

  const imp = document.getElementById('impactsInput').value.trim();
  if (!imp) {
    showError('impactsError', 'Impacts are required.'); valid = false;
  } else if (!/^[+\-](?:,[+\-])*$/.test(imp)) {
    showError('impactsError', 'Must be comma-separated + or - signs.'); valid = false;
  } else { showError('impactsError', ''); }

  if (w && imp) {
    const wc = w.split(',').length, ic = imp.split(',').length;
    if (wc !== ic) {
      showError('impactsError', `Weights count (${wc}) ≠ impacts count (${ic}).`);
      valid = false;
    }
  }

  const email = document.getElementById('emailInput').value.trim();
  if (!email) {
    showError('emailError', 'Email is required.'); valid = false;
  } else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
    showError('emailError', 'Please enter a valid email address.'); valid = false;
  } else { showError('emailError', ''); }

  return valid;
}

form.addEventListener('submit', async (e) => {
  e.preventDefault();
  if (!validateForm()) return;
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span>Processing...';
  box.style.display = 'none';
  note.style.display = 'none';
  try {
    const res  = await fetch('/run', { method: 'POST', body: new FormData(form) });
    const json = await res.json();
    box.style.display = 'block';
    if (json.success) {
      box.className = 'status-box status-success';
      box.textContent = '✓ ' + json.message;
      note.style.display = 'block';
    } else {
      box.className = 'status-box status-error';
      box.textContent = '✗ ' + json.message;
    }
  } catch {
    box.style.display = 'block';
    box.className = 'status-box status-error';
    box.textContent = '✗ Network error. Please try again.';
  }
  btn.disabled = false;
  btn.innerHTML = 'Submit';
});
</script>
</body>
</html>
"""

# ── Ordinal encoding ──────────────────────────────────────────────────────────
ORDINAL_MAPS = [
    ({'no','yes'},                                          {'no':0,'yes':1}),
    ({'false','true'},                                      {'false':0,'true':1}),
    ({'low','medium','high'},                               {'low':1,'medium':2,'high':3}),
    ({'bad','moderate','good'},                             {'bad':1,'moderate':2,'good':3}),
    ({'poor','average','good'},                             {'poor':1,'average':2,'good':3}),
    ({'weak','moderate','strong'},                          {'weak':1,'moderate':2,'strong':3}),
    ({'small','medium','large'},                            {'small':1,'medium':2,'large':3}),
    ({'poor','average','good','excellent'},                 {'poor':1,'average':2,'good':3,'excellent':4}),
    ({'low','medium','high','very high'},                   {'low':1,'medium':2,'high':3,'very high':4}),
    ({'very bad','bad','moderate','good','very good'},      {'very bad':1,'bad':2,'moderate':3,'good':4,'very good':5}),
    ({'very low','low','medium','high','very high'},        {'very low':1,'low':2,'medium':3,'high':4,'very high':5}),
    ({'very poor','poor','average','good','excellent'},     {'very poor':1,'poor':2,'average':3,'good':4,'excellent':5}),
]

def encode_df(df):
    df = df.copy()
    for col in df.columns[1:]:
        if pd.api.types.is_numeric_dtype(df[col]):
            continue
        norm  = df[col].dropna().astype(str).str.lower().str.strip()
        uvals = set(norm.unique())
        matched = False
        for known, mapping in ORDINAL_MAPS:
            if uvals.issubset(known):
                df[col] = df[col].astype(str).str.lower().str.strip().map(mapping).astype(float)
                matched = True
                break
        if not matched:
            raise ValueError(f"Column '{col}' has unrecognised text values: {sorted(uvals)}")
    return df

# ── TOPSIS engine ─────────────────────────────────────────────────────────────
def run_topsis(df, weights, impacts):
    matrix      = df.iloc[:, 1:].values.astype(float)
    denom       = np.sqrt((matrix**2).sum(axis=0)); denom[denom==0] = 1
    norm        = matrix / denom
    w_arr       = np.array(weights) / np.sum(weights)
    weighted    = norm * w_arr
    ideal_best  = np.array([weighted[:,j].max() if imp=='+' else weighted[:,j].min()
                             for j,imp in enumerate(impacts)])
    ideal_worst = np.array([weighted[:,j].min() if imp=='+' else weighted[:,j].max()
                             for j,imp in enumerate(impacts)])
    d_best      = np.sqrt(((weighted - ideal_best)**2).sum(axis=1))
    d_worst     = np.sqrt(((weighted - ideal_worst)**2).sum(axis=1))
    denom_s     = d_best + d_worst
    score       = np.where(denom_s==0, 0.0, d_worst / np.where(denom_s==0, 1, denom_s))
    rank        = pd.Series(score).rank(method='dense', ascending=False).astype(int)
    result      = df.copy()
    result['Topsis Score'] = score.round(4)
    result['Rank']         = rank.values
    return result

# ── Sensitivity HTML generator ────────────────────────────────────────────────
def generate_sensitivity_html(alternatives, criteria, impacts, weights, raw_matrix, source_name):
    # Look for the template inside the package folder
    template_path = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        'Topsis_Anvvi_102317133',
        'sensitivity_template.html'
    )
    if not os.path.exists(template_path):
        return None  # silently skip if template missing

    with open(template_path, 'r', encoding='utf-8') as f:
        html = f.read()

    html = html.replace('{{SOURCE_FILE}}',  source_name)
    html = html.replace('{{ALTERNATIVES}}', json.dumps(alternatives))
    html = html.replace('{{CRITERIA}}',     json.dumps(criteria))
    html = html.replace('{{IMPACTS}}',      json.dumps(impacts))
    html = html.replace('{{INIT_WEIGHTS}}', json.dumps(weights))
    html = html.replace('{{RAW_MATRIX}}',   json.dumps(raw_matrix))
    return html.encode('utf-8')

# ── Email sender (multiple attachments) ───────────────────────────────────────
def send_email(to_addr, attachments):
    """
    attachments = list of (bytes, filename) tuples
    """
    msg            = MIMEMultipart()
    msg['From']    = SMTP_EMAIL
    msg['To']      = to_addr
    msg['Subject'] = 'Your TOPSIS Results'

    # Build body depending on how many files attached
    filenames = [name for _, name in attachments]
    has_dash  = 'topsis_sensitivity.html' in filenames

    body = (
        "Hello,\n\n"
        "Your TOPSIS analysis is complete. Please find the following attached:\n\n"
        "  1. topsis_result.csv\n"
        "     Ranked results with Topsis Score (0–1, higher = better) and Rank columns.\n\n"
    )
    if has_dash:
        body += (
            "  2. topsis_sensitivity.html\n"
            "     Interactive sensitivity dashboard — save and open in any browser.\n"
            "     Drag the weight sliders to see how rankings shift in real time.\n\n"
        )
    body += "Best regards,\nTOPSIS Web Service"
    msg.attach(MIMEText(body, 'plain'))

    for file_bytes, filename in attachments:
        part = MIMEBase('application', 'octet-stream')
        part.set_payload(file_bytes)
        encoders.encode_base64(part)
        part.add_header('Content-Disposition', f'attachment; filename="{filename}"')
        msg.attach(part)

    with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as s:
        s.ehlo()
        s.starttls()
        s.login(SMTP_EMAIL, SMTP_PASSWORD)
        s.sendmail(SMTP_EMAIL, to_addr, msg.as_string())

# ── Routes ────────────────────────────────────────────────────────────────────
@app.route('/')
def index():
    return render_template_string(HTML)

@app.route('/run', methods=['POST'])
def run():
    # 1. Get inputs
    file        = request.files.get('file')
    weights_str = request.form.get('weights', '').strip()
    impacts_str = request.form.get('impacts', '').strip()
    email       = request.form.get('email',   '').strip()

    # 2. Validate
    if not file or file.filename == '':
        return jsonify(success=False, message='No file uploaded.')
    if not file.filename.lower().endswith(('.csv', '.xlsx', '.xls')):
        return jsonify(success=False, message='Only .csv and .xlsx/.xls files accepted.')
    if not re.match(r'^[^\s@]+@[^\s@]+\.[^\s@]+$', email):
        return jsonify(success=False, message='Invalid email address.')

    try:
        weight_list = [float(w) for w in weights_str.split(',')]
        if any(w <= 0 for w in weight_list): raise ValueError()
    except ValueError:
        return jsonify(success=False, message='Weights must be comma-separated positive numbers.')

    impact_list = impacts_str.split(',')
    if any(i not in ('+', '-') for i in impact_list):
        return jsonify(success=False, message='Impacts must be + or - signs, comma-separated.')
    if len(weight_list) != len(impact_list):
        return jsonify(success=False,
                       message=f'Weights ({len(weight_list)}) and impacts ({len(impact_list)}) count must match.')

    # 3. Read file
    source_name = file.filename
    try:
        df = pd.read_csv(file) if file.filename.lower().endswith('.csv') else pd.read_excel(file)
    except Exception as e:
        return jsonify(success=False, message=f'Could not read file: {e}')

    if df.shape[1] < 3:
        return jsonify(success=False, message='File needs at least 3 columns (name + 2 criteria).')

    n_criteria = df.shape[1] - 1
    if len(weight_list) != n_criteria:
        return jsonify(success=False,
                       message=f'Weights/impacts count ({len(weight_list)}) must equal '
                               f'number of criteria columns ({n_criteria}).')

    # 4. Encode + run TOPSIS
    try:
        encoded_df = encode_df(df)
        result_df  = run_topsis(encoded_df, weight_list, impact_list)
    except Exception as e:
        return jsonify(success=False, message=str(e))

    # 5. Build CSV bytes
    buf = io.StringIO()
    result_df.to_csv(buf, index=False)
    csv_bytes = buf.getvalue().encode('utf-8')

    # 6. Build sensitivity HTML bytes
    #    Use encoded_df columns (excludes Topsis Score / Rank added by run_topsis)
    alternatives = list(encoded_df.iloc[:, 0].astype(str))
    criteria     = list(encoded_df.columns[1:])
    raw_matrix   = encoded_df.iloc[:, 1:].values.tolist()

    html_bytes = generate_sensitivity_html(
        alternatives = alternatives,
        criteria     = criteria,
        impacts      = impact_list,
        weights      = weight_list,
        raw_matrix   = raw_matrix,
        source_name  = source_name,
    )

    # 7. Assemble attachments
    attachments = [(csv_bytes, 'topsis_result.csv')]
    if html_bytes:
        attachments.append((html_bytes, 'topsis_sensitivity.html'))

    # 8. Send email
    try:
        send_email(email, attachments)
    except smtplib.SMTPAuthenticationError:
        return jsonify(success=False,
                       message='Email auth failed. Check SMTP_EMAIL and SMTP_PASSWORD in app.py.')
    except Exception as e:
        return jsonify(success=False, message=f'Failed to send email: {e}')

    n_files = len(attachments)
    return jsonify(success=True,
                   message=f'Done! {n_files} file{"s" if n_files>1 else ""} sent to {email}.')


if __name__ == '__main__':
    app.run(debug=True)

