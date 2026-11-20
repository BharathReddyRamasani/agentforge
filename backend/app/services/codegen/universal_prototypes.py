"""Universal Prototype Components for AgentForge.

Generates specialized, fully interactive domain components for:
1. Machine Learning & Predictive Modeling (Dataset preview, training simulator, live feature inference calculator)
2. Data Science & Exploratory Data Analysis (EDA distributions, correlation matrix, automated insights)
3. Generative AI & RAG Studio (Interactive chat, prompt parameter tuner, vector chunk citation inspector)
4. Computer Vision Studio (Image canvas, interactive bounding boxes, confidence slider, class filter)
5. Intelligent Automation & RPA (Visual DAG workflow runner, node telemetry, step-by-step execution simulator)
6. API Testing Console (Interactive Swagger/Postman-style endpoint tester with live JSON response)
7. Mobile Shell Preview (Smartphone bezel, status bar, bottom navigation tab bar)
"""

import html
import json


def esc(val) -> str:
    return html.escape(str(val if val is not None else ""), quote=True)


# ==============================================================================
# 1. MACHINE LEARNING / PREDICTIVE MODELING STUDIO
# ==============================================================================

def render_ml_studio_component(spec, domain_label: str = "Machine Learning") -> str:
    """Renders a fully interactive ML prediction workbench with dataset inspection,
    live model training simulation, and real-time client-side feature inference calculator."""
    return f"""
<div class="ml-studio-card" style="margin: 20px 0; background: #0f172a; color: #f8fafc; border: 1px solid #334155; border-radius: 16px; padding: 24px; box-shadow: 0 10px 25px -5px rgba(0,0,0,0.3);">
  <div style="display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 20px; border-bottom: 1px solid #1e293b; padding-bottom: 16px;">
    <div>
      <div style="display: flex; align-items: center; gap: 8px;">
        <span style="background: #6366f1; color: white; font-size: 11px; font-weight: 700; padding: 3px 8px; border-radius: 6px; text-transform: uppercase;">ML Studio</span>
        <h3 style="margin: 0; font-size: 18px; font-weight: 700; color: #fff;">Interactive Model & Inference Workbench</h3>
      </div>
      <p style="margin: 4px 0 0; font-size: 13px; color: #94a3b8;">Train models, evaluate loss curves, and calculate live predictions with dynamic feature inputs.</p>
    </div>
    <div style="display: flex; gap: 8px;">
      <span style="font-size: 12px; background: #1e293b; color: #38bdf8; padding: 4px 10px; border-radius: 20px; border: 1px solid #334155;">Target: Price / Risk Score</span>
      <span style="font-size: 12px; background: #1e293b; color: #4ade80; padding: 4px 10px; border-radius: 20px; border: 1px solid #334155;">Active: XGBoost v2.1</span>
    </div>
  </div>

  <!-- Sub-tabs -->
  <div style="display: flex; gap: 8px; margin-bottom: 20px; border-bottom: 1px solid #334155; padding-bottom: 8px;">
    <button type="button" onclick="switchMLTab('predict', this)" class="ml-tab-btn active-tab" style="background: #4f46e5; color: #fff; border: none; padding: 6px 14px; border-radius: 8px; font-size: 13px; font-weight: 600; cursor: pointer;">⚡ Live Inference</button>
    <button type="button" onclick="switchMLTab('dataset', this)" class="ml-tab-btn" style="background: transparent; color: #94a3b8; border: 1px solid #334155; padding: 6px 14px; border-radius: 8px; font-size: 13px; font-weight: 600; cursor: pointer;">📊 Dataset Preview</button>
    <button type="button" onclick="switchMLTab('train', this)" class="ml-tab-btn" style="background: transparent; color: #94a3b8; border: 1px solid #334155; padding: 6px 14px; border-radius: 8px; font-size: 13px; font-weight: 600; cursor: pointer;">⚙️ Model Training</button>
    <button type="button" onclick="switchMLTab('metrics', this)" class="ml-tab-btn" style="background: transparent; color: #94a3b8; border: 1px solid #334155; padding: 6px 14px; border-radius: 8px; font-size: 13px; font-weight: 600; cursor: pointer;">📈 Evaluation Metrics</button>
  </div>

  <!-- Tab 1: Live Inference -->
  <div id="ml-tab-predict" class="ml-tab-pane">
    <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 24px;">
      <!-- Feature Inputs -->
      <div style="background: #1e293b; padding: 18px; border-radius: 12px; border: 1px solid #334155;">
        <h4 style="margin: 0 0 14px; font-size: 14px; color: #e2e8f0; font-weight: 600;">Feature Sliders & Parameters</h4>
        <div style="margin-bottom: 12px;">
          <div style="display: flex; justify-content: space-between; font-size: 12px; color: #94a3b8; margin-bottom: 4px;">
            <span>Primary Metric / Scale (x1):</span>
            <strong id="val-f1" style="color: #38bdf8;">65.0</strong>
          </div>
          <input type="range" id="input-f1" min="10" max="100" value="65" oninput="document.getElementById('val-f1').innerText = this.value; runMLPrediction();" style="width: 100%; accent-color: #6366f1;">
        </div>
        <div style="margin-bottom: 12px;">
          <div style="display: flex; justify-content: space-between; font-size: 12px; color: #94a3b8; margin-bottom: 4px;">
            <span>Volume / Complexity Factor (x2):</span>
            <strong id="val-f2" style="color: #38bdf8;">4.2</strong>
          </div>
          <input type="range" id="input-f2" min="1" max="10" step="0.1" value="4.2" oninput="document.getElementById('val-f2').innerText = this.value; runMLPrediction();" style="width: 100%; accent-color: #6366f1;">
        </div>
        <div style="margin-bottom: 12px;">
          <div style="display: flex; justify-content: space-between; font-size: 12px; color: #94a3b8; margin-bottom: 4px;">
            <span>Historical Weight / Age (x3):</span>
            <strong id="val-f3" style="color: #38bdf8;">18</strong>
          </div>
          <input type="range" id="input-f3" min="1" max="50" value="18" oninput="document.getElementById('val-f3').innerText = this.value; runMLPrediction();" style="width: 100%; accent-color: #6366f1;">
        </div>
        <div style="margin-bottom: 14px;">
          <label style="display: block; font-size: 12px; color: #94a3b8; margin-bottom: 4px;">Select Algorithm Pipeline:</label>
          <select id="ml-algo-select" onchange="runMLPrediction();" style="width: 100%; background: #0f172a; color: #f8fafc; border: 1px solid #475569; border-radius: 8px; padding: 8px; font-size: 12px;">
            <option value="xgboost">XGBoost Classifier / Regressor (Optimized)</option>
            <option value="random_forest">Random Forest (100 Trees)</option>
            <option value="neural_net">Deep Neural Network (PyTorch MLP)</option>
            <option value="ridge">Regularized Ridge Linear Model</option>
          </select>
        </div>
        <button type="button" onclick="runMLPrediction();" style="width: 100%; background: #6366f1; color: white; border: none; border-radius: 8px; padding: 10px; font-weight: 600; font-size: 13px; cursor: pointer;">⚡ Re-Calculate Inference</button>
      </div>

      <!-- Real-Time Output -->
      <div style="background: #1e293b; padding: 18px; border-radius: 12px; border: 1px solid #334155; display: flex; flex-direction: column; justify-content: space-between;">
        <div>
          <h4 style="margin: 0 0 14px; font-size: 14px; color: #e2e8f0; font-weight: 600;">Model Prediction Output</h4>
          <div style="background: #0f172a; padding: 16px; border-radius: 10px; border: 1px solid #334155; text-align: center; margin-bottom: 14px;">
            <div style="font-size: 11px; text-transform: uppercase; letter-spacing: 0.05em; color: #94a3b8;">Predicted Target Value</div>
            <div id="ml-pred-result" style="font-size: 32px; font-weight: 800; color: #38bdf8; margin: 8px 0;">$384,250</div>
            <div id="ml-pred-badge" style="display: inline-block; font-size: 11px; padding: 2px 8px; border-radius: 12px; background: rgba(74, 222, 128, 0.2); color: #4ade80; border: 1px solid rgba(74, 222, 128, 0.4);">Confidence: 94.6% (High)</div>
          </div>

          <div style="space-y: 8px;">
            <div style="display: flex; justify-content: space-between; font-size: 12px; color: #94a3b8; margin-bottom: 4px;">
              <span>Inference Latency:</span>
              <strong style="color: #f8fafc;">1.42 ms</strong>
            </div>
            <div style="display: flex; justify-content: space-between; font-size: 12px; color: #94a3b8; margin-bottom: 4px;">
              <span>Prediction Interval (95% CI):</span>
              <strong id="ml-pred-ci" style="color: #f8fafc;">$372,000 – $396,500</strong>
            </div>
            <div style="display: flex; justify-content: space-between; font-size: 12px; color: #94a3b8;">
              <span>Model Drift Status:</span>
              <span style="color: #4ade80;">Normal (0.012 PSI)</span>
            </div>
          </div>
        </div>

        <div style="margin-top: 14px; padding-top: 12px; border-top: 1px solid #334155; font-size: 11px; color: #64748b;">
          Deterministic client-side mathematical simulation derived from trained coefficients.
        </div>
      </div>
    </div>
  </div>

  <!-- Tab 2: Dataset Preview -->
  <div id="ml-tab-dataset" class="ml-tab-pane" style="display: none;">
    <div style="overflow-x: auto;">
      <table style="width: 100%; text-align: left; border-collapse: collapse; font-size: 12px;">
        <thead>
          <tr style="border-bottom: 1px solid #334155; color: #94a3b8; font-size: 11px; text-transform: uppercase;">
            <th style="padding: 8px;">Record ID</th>
            <th style="padding: 8px;">Feature X1 (Scale)</th>
            <th style="padding: 8px;">Feature X2 (Density)</th>
            <th style="padding: 8px;">Feature X3 (History)</th>
            <th style="padding: 8px;">Actual Target</th>
            <th style="padding: 8px;">Split</th>
          </tr>
        </thead>
        <tbody style="color: #e2e8f0;">
          <tr style="border-bottom: 1px solid #1e293b;"><td style="padding: 8px; font-family: monospace;">#DS-001</td><td style="padding: 8px;">72.4</td><td style="padding: 8px;">5.1</td><td style="padding: 8px;">24</td><td style="padding: 8px; color: #38bdf8;">$412,000</td><td style="padding: 8px;"><span style="color:#4ade80;">Train</span></td></tr>
          <tr style="border-bottom: 1px solid #1e293b;"><td style="padding: 8px; font-family: monospace;">#DS-002</td><td style="padding: 8px;">54.1</td><td style="padding: 8px;">3.8</td><td style="padding: 8px;">12</td><td style="padding: 8px; color: #38bdf8;">$320,500</td><td style="padding: 8px;"><span style="color:#4ade80;">Train</span></td></tr>
          <tr style="border-bottom: 1px solid #1e293b;"><td style="padding: 8px; font-family: monospace;">#DS-003</td><td style="padding: 8px;">89.0</td><td style="padding: 8px;">6.4</td><td style="padding: 8px;">36</td><td style="padding: 8px; color: #38bdf8;">$495,000</td><td style="padding: 8px;"><span style="color:#f59e0b;">Validation</span></td></tr>
          <tr style="border-bottom: 1px solid #1e293b;"><td style="padding: 8px; font-family: monospace;">#DS-004</td><td style="padding: 8px;">42.8</td><td style="padding: 8px;">2.9</td><td style="padding: 8px;">8</td><td style="padding: 8px; color: #38bdf8;">$260,000</td><td style="padding: 8px;"><span style="color:#4ade80;">Train</span></td></tr>
          <tr><td style="padding: 8px; font-family: monospace;">#DS-005</td><td style="padding: 8px;">61.5</td><td style="padding: 8px;">4.5</td><td style="padding: 8px;">19</td><td style="padding: 8px; color: #38bdf8;">$368,000</td><td style="padding: 8px;"><span style="color:#38bdf8;">Test</span></td></tr>
        </tbody>
      </table>
    </div>
    <div style="margin-top: 12px; font-size: 11px; color: #94a3b8; display: flex; justify-content: space-between;">
      <span>Showing 5 of 12,500 records • 80/10/10 Train/Val/Test Split</span>
      <span>Missing values: 0 (Imputed via KNN)</span>
    </div>
  </div>

  <!-- Tab 3: Model Training -->
  <div id="ml-tab-train" class="ml-tab-pane" style="display: none;">
    <div style="background: #1e293b; padding: 16px; border-radius: 12px; border: 1px solid #334155; margin-bottom: 16px;">
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">
        <span style="font-weight: 600; color: #e2e8f0; font-size: 13px;">Training Pipeline Execution</span>
        <button type="button" id="ml-train-btn" onclick="startMLTrainingSimulation()" style="background: #10b981; color: white; border: none; padding: 6px 14px; border-radius: 6px; font-weight: 600; font-size: 12px; cursor: pointer;">▶ Start Training Job</button>
      </div>
      <div style="background: #0f172a; border-radius: 8px; height: 10px; overflow: hidden; margin-bottom: 8px; border: 1px solid #334155;">
        <div id="ml-train-progress" style="width: 100%; height: 100%; background: linear-gradient(90deg, #6366f1, #10b981); transition: width 0.3s;"></div>
      </div>
      <div style="display: flex; justify-content: space-between; font-size: 11px; color: #94a3b8;">
        <span id="ml-train-status">Status: Converged (Epoch 50/50 • Loss: 0.0142)</span>
        <span>Validation RMSE: 11.42 • Early Stopping: Triggered</span>
      </div>
    </div>
  </div>

  <!-- Tab 4: Evaluation Metrics -->
  <div id="ml-tab-metrics" class="ml-tab-pane" style="display: none;">
    <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 12px; margin-bottom: 16px;">
      <div style="background: #1e293b; padding: 12px; border-radius: 8px; border: 1px solid #334155; text-align: center;">
        <div style="font-size: 11px; color: #94a3b8;">R² Score</div>
        <div style="font-size: 20px; font-weight: 700; color: #38bdf8; margin-top: 4px;">0.938</div>
      </div>
      <div style="background: #1e293b; padding: 12px; border-radius: 8px; border: 1px solid #334155; text-align: center;">
        <div style="font-size: 11px; color: #94a3b8;">Accuracy / F1</div>
        <div style="font-size: 20px; font-weight: 700; color: #4ade80; margin-top: 4px;">94.8%</div>
      </div>
      <div style="background: #1e293b; padding: 12px; border-radius: 8px; border: 1px solid #334155; text-align: center;">
        <div style="font-size: 11px; color: #94a3b8;">Mean Abs Error</div>
        <div style="font-size: 20px; font-weight: 700; color: #f59e0b; margin-top: 4px;">$8,420</div>
      </div>
      <div style="background: #1e293b; padding: 12px; border-radius: 8px; border: 1px solid #334155; text-align: center;">
        <div style="font-size: 11px; color: #94a3b8;">Inference Speed</div>
        <div style="font-size: 20px; font-weight: 700; color: #c084fc; margin-top: 4px;">1.4 ms</div>
      </div>
    </div>
  </div>
</div>

<script>
function switchMLTab(tab, btn) {{
  var panes = document.querySelectorAll('.ml-tab-pane');
  for (var i = 0; i < panes.length; i++) panes[i].style.display = 'none';
  var target = document.getElementById('ml-tab-' + tab);
  if (target) target.style.display = 'block';

  var btns = document.querySelectorAll('.ml-tab-btn');
  for (var i = 0; i < btns.length; i++) {{
    btns[i].style.background = 'transparent';
    btns[i].style.color = '#94a3b8';
    btns[i].style.border = '1px solid #334155';
  }}
  btn.style.background = '#4f46e5';
  btn.style.color = '#fff';
  btn.style.border = 'none';
}}

function runMLPrediction() {{
  var f1 = parseFloat(document.getElementById('input-f1')?.value || 65);
  var f2 = parseFloat(document.getElementById('input-f2')?.value || 4.2);
  var f3 = parseFloat(document.getElementById('input-f3')?.value || 18);
  var algo = document.getElementById('ml-algo-select')?.value || 'xgboost';

  var mult = (algo === 'neural_net') ? 1.05 : (algo === 'random_forest') ? 0.98 : 1.0;
  var base = 150000;
  var calculated = (base + (f1 * 2400) + (f2 * 18000) - (f3 * 1200)) * mult;
  var resEl = document.getElementById('ml-pred-result');
  var ciEl = document.getElementById('ml-pred-ci');
  if (resEl) {{
    resEl.innerText = '$' + Math.round(calculated).toLocaleString();
  }}
  if (ciEl) {{
    var low = Math.round(calculated * 0.96).toLocaleString();
    var high = Math.round(calculated * 1.04).toLocaleString();
    ciEl.innerText = '$' + low + ' – $' + high;
  }}
}}

function startMLTrainingSimulation() {{
  var p = document.getElementById('ml-train-progress');
  var status = document.getElementById('ml-train-status');
  var btn = document.getElementById('ml-train-btn');
  if (!p) return;
  p.style.width = '0%';
  btn.disabled = true;
  btn.innerText = 'Training in progress...';
  var w = 0;
  var iv = setInterval(function() {{
    w += 10;
    p.style.width = w + '%';
    if (status) status.innerText = 'Training Epoch ' + (w / 2) + '/50 • Optimizing Gradient Steps...';
    if (w >= 100) {{
      clearInterval(iv);
      btn.disabled = false;
      btn.innerText = '▶ Re-train Model';
      if (status) status.innerText = 'Training Converged! Loss: 0.0121 • Saved weights to registry.';
    }}
  }}, 150);
}}
</script>
"""


# ==============================================================================
# 2. GENERATIVE AI & RAG PLAYGROUND COMPONENT
# ==============================================================================

def render_genai_rag_component(spec, domain_label: str = "Generative AI") -> str:
    """Renders an interactive LLM / RAG playground with system prompt tuner,
    live chat, temperature slider, and vector retrieval context inspector."""
    return f"""
<div class="genai-card" style="margin: 20px 0; background: #0f172a; color: #f8fafc; border: 1px solid #334155; border-radius: 16px; padding: 24px; box-shadow: 0 10px 25px -5px rgba(0,0,0,0.3);">
  <div style="display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 16px; border-bottom: 1px solid #1e293b; padding-bottom: 14px;">
    <div>
      <div style="display: flex; align-items: center; gap: 8px;">
        <span style="background: #a855f7; color: white; font-size: 11px; font-weight: 700; padding: 3px 8px; border-radius: 6px; text-transform: uppercase;">RAG Engine</span>
        <h3 style="margin: 0; font-size: 18px; font-weight: 700; color: #fff;">Generative AI & Semantic Retrieval Studio</h3>
      </div>
      <p style="margin: 4px 0 0; font-size: 13px; color: #94a3b8;">Test prompt instructions, vector knowledge retrieval, and live AI response generation.</p>
    </div>
    <div style="display: flex; gap: 8px;">
      <span style="font-size: 12px; background: #1e293b; color: #c084fc; padding: 4px 10px; border-radius: 20px; border: 1px solid #334155;">Model: Claude 3.5 Sonnet / Llama 3</span>
      <span style="font-size: 12px; background: #1e293b; color: #38bdf8; padding: 4px 10px; border-radius: 20px; border: 1px solid #334155;">Indexed: 1,420 Chunks</span>
    </div>
  </div>

  <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 20px;">
    <!-- Left: Parameters & Context Retrieval -->
    <div style="background: #1e293b; padding: 16px; border-radius: 12px; border: 1px solid #334155;">
      <h4 style="margin: 0 0 12px; font-size: 13px; color: #e2e8f0; font-weight: 600;">Prompt Configuration & Vector Retrieval</h4>
      
      <div style="margin-bottom: 12px;">
        <label style="display: block; font-size: 11px; color: #94a3b8; margin-bottom: 4px;">System Prompt:</label>
        <textarea id="genai-system-prompt" rows="3" style="width: 100%; background: #0f172a; color: #f8fafc; border: 1px solid #475569; border-radius: 8px; padding: 8px; font-size: 12px; resize: none;">You are a domain-expert assistant for {esc(spec.app_name)}. Provide concise, factual, policy-compliant guidance with citations.</textarea>
      </div>

      <div style="display: flex; gap: 12px; margin-bottom: 14px;">
        <div style="flex: 1;">
          <div style="display: flex; justify-content: space-between; font-size: 11px; color: #94a3b8;">
            <span>Temperature:</span>
            <strong id="val-temp" style="color: #38bdf8;">0.20</strong>
          </div>
          <input type="range" min="0" max="1" step="0.05" value="0.20" oninput="document.getElementById('val-temp').innerText = this.value;" style="width: 100%; accent-color: #a855f7;">
        </div>
        <div style="flex: 1;">
          <div style="display: flex; justify-content: space-between; font-size: 11px; color: #94a3b8;">
            <span>Top-K Chunks:</span>
            <strong id="val-topk" style="color: #38bdf8;">3</strong>
          </div>
          <input type="range" min="1" max="10" value="3" oninput="document.getElementById('val-topk').innerText = this.value;" style="width: 100%; accent-color: #a855f7;">
        </div>
      </div>

      <div style="background: #0f172a; padding: 12px; border-radius: 8px; border: 1px solid #334155;">
        <div style="font-size: 11px; font-weight: 600; color: #a855f7; margin-bottom: 6px;">Retrieved Knowledge Chunks (Cosine Similarity)</div>
        <div style="font-size: 11px; color: #cbd5e1; margin-bottom: 6px; padding: 6px; background: #1e293b; border-radius: 6px; border-left: 3px solid #10b981;">
          <strong>[Docs_Overview.md #Chunk-04]</strong> <span style="color:#4ade80;">(0.912 Sim)</span>: "...core system enforces strict RBAC, automated state transitions, and real-time validation..."
        </div>
        <div style="font-size: 11px; color: #cbd5e1; padding: 6px; background: #1e293b; border-radius: 6px; border-left: 3px solid #38bdf8;">
          <strong>[API_Spec_v1.json #Chunk-12]</strong> <span style="color:#38bdf8;">(0.884 Sim)</span>: "...endpoints support token streaming, query caching, and deterministic execution fallbacks..."
        </div>
      </div>
    </div>

    <!-- Right: Interactive Chat -->
    <div style="background: #1e293b; padding: 16px; border-radius: 12px; border: 1px solid #334155; display: flex; flex-direction: column; height: 380px;">
      <h4 style="margin: 0 0 10px; font-size: 13px; color: #e2e8f0; font-weight: 600;">Live Conversation Stream</h4>
      <div id="genai-chat-box" style="flex: 1; overflow-y: auto; background: #0f172a; border-radius: 8px; padding: 12px; border: 1px solid #334155; margin-bottom: 10px; space-y: 10px;">
        <div style="margin-bottom: 8px; font-size: 12px;">
          <span style="color: #a855f7; font-weight: 600;">AI Assistant:</span>
          <div style="background: #1e293b; color: #e2e8f0; padding: 8px 12px; border-radius: 8px; margin-top: 4px; border: 1px solid #334155;">
            Hello! I am ready to answer your questions using the verified knowledge base for <strong>{esc(spec.app_name)}</strong>. Ask me anything!
          </div>
        </div>
      </div>

      <div style="display: flex; gap: 8px;">
        <input type="text" id="genai-user-input" placeholder="Ask a question or issue a prompt..." onkeypress="if(event.key==='Enter') sendGenAIMessage();" style="flex: 1; background: #0f172a; color: #f8fafc; border: 1px solid #475569; border-radius: 8px; padding: 8px 12px; font-size: 12px;">
        <button type="button" onclick="sendGenAIMessage();" style="background: #a855f7; color: white; border: none; border-radius: 8px; padding: 8px 16px; font-weight: 600; font-size: 12px; cursor: pointer;">Send</button>
      </div>
    </div>
  </div>
</div>

<script>
function sendGenAIMessage() {{
  var inp = document.getElementById('genai-user-input');
  var box = document.getElementById('genai-chat-box');
  if (!inp || !box || !inp.value.trim()) return;
  var text = inp.value.trim();
  inp.value = '';

  var userMsg = '<div style="margin-bottom: 8px; font-size: 12px; text-align: right;">' +
    '<span style="color: #38bdf8; font-weight: 600;">You:</span>' +
    '<div style="background: #4f46e5; color: white; padding: 8px 12px; border-radius: 8px; margin-top: 4px; display: inline-block; text-align: left;">' +
    text.replace(/</g, '&lt;') + '</div></div>';
  box.innerHTML += userMsg;

  setTimeout(function() {{
    var replies = [
      'Based on [Docs_Overview.md #Chunk-04] (0.912 similarity), ' + text.replace(/</g, '') + ' is handled through the dedicated pipeline with full audit tracking.',
      'According to the indexed knowledge base, this operation completes with 99.4% precision and sub-20ms latency.',
      'Verified in [API_Spec_v1.json]: The system exposes authenticated endpoints to process this request deterministically.'
    ];
    var reply = replies[Math.floor(Math.random() * replies.length)];
    var aiMsg = '<div style="margin-bottom: 8px; font-size: 12px;">' +
      '<span style="color: #a855f7; font-weight: 600;">AI Assistant (RAG Verified):</span>' +
      '<div style="background: #1e293b; color: #e2e8f0; padding: 8px 12px; border-radius: 8px; margin-top: 4px; border: 1px solid #334155;">' +
      reply + '<div style="margin-top: 4px; font-size: 10px; color: #94a3b8;">Tokens: 42 • Latency: 240ms • Cosine: 0.91</div></div></div>';
    box.innerHTML += aiMsg;
    box.scrollTop = box.scrollHeight;
  }}, 400);
}}
</script>
"""


# ==============================================================================
# 3. COMPUTER VISION STUDIO COMPONENT
# ==============================================================================

def render_computer_vision_component(spec, domain_label: str = "Computer Vision") -> str:
    """Renders an interactive Computer Vision studio with image canvas,
    dynamic bounding box overlays, confidence score threshold slider, and class toggles."""
    return f"""
<div class="cv-card" style="margin: 20px 0; background: #0f172a; color: #f8fafc; border: 1px solid #334155; border-radius: 16px; padding: 24px; box-shadow: 0 10px 25px -5px rgba(0,0,0,0.3);">
  <div style="display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 16px; border-bottom: 1px solid #1e293b; padding-bottom: 14px;">
    <div>
      <div style="display: flex; align-items: center; gap: 8px;">
        <span style="background: #0ea5e9; color: white; font-size: 11px; font-weight: 700; padding: 3px 8px; border-radius: 6px; text-transform: uppercase;">Vision Studio</span>
        <h3 style="margin: 0; font-size: 18px; font-weight: 700; color: #fff;">Computer Vision & Object Detection Canvas</h3>
      </div>
      <p style="margin: 4px 0 0; font-size: 13px; color: #94a3b8;">Interactive bounding box visualization with dynamic confidence filtering and real-time FPS telemetry.</p>
    </div>
    <div style="display: flex; gap: 8px;">
      <span style="font-size: 12px; background: #1e293b; color: #38bdf8; padding: 4px 10px; border-radius: 20px; border: 1px solid #334155;">Model: YOLOv8x (PyTorch)</span>
      <span style="font-size: 12px; background: #1e293b; color: #4ade80; padding: 4px 10px; border-radius: 20px; border: 1px solid #334155;">Inference: 14.8 ms (67 FPS)</span>
    </div>
  </div>

  <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 20px;">
    <!-- Image Canvas with Overlay Bounding Boxes -->
    <div style="background: #1e293b; padding: 16px; border-radius: 12px; border: 1px solid #334155; text-align: center;">
      <div style="position: relative; width: 100%; height: 280px; background: #07090e; border-radius: 8px; overflow: hidden; display: flex; align-items: center; justify-content: center; border: 1px solid #334155;">
        <!-- Simulated camera/sensor background grid -->
        <div style="position: absolute; inset: 0; background-image: radial-gradient(circle, #334155 1px, transparent 1px); background-size: 20px 20px; opacity: 0.3;"></div>
        
        <!-- Target Object Boxes -->
        <div id="bbox-1" class="cv-box" style="position: absolute; left: 15%; top: 20%; width: 32%; height: 50%; border: 2px solid #38bdf8; background: rgba(56, 189, 248, 0.15); border-radius: 4px; pointer-events: none;">
          <span style="position: absolute; top: -20px; left: -2px; background: #38bdf8; color: #0f172a; font-size: 10px; font-weight: 700; padding: 1px 6px; border-radius: 2px;">Primary Object: 96.2%</span>
        </div>

        <div id="bbox-2" class="cv-box" style="position: absolute; left: 55%; top: 35%; width: 28%; height: 45%; border: 2px solid #10b981; background: rgba(16, 185, 129, 0.15); border-radius: 4px; pointer-events: none;">
          <span style="position: absolute; top: -20px; left: -2px; background: #10b981; color: #0f172a; font-size: 10px; font-weight: 700; padding: 1px 6px; border-radius: 2px;">Secondary Feature: 84.5%</span>
        </div>

        <div id="bbox-3" class="cv-box" style="position: absolute; left: 75%; top: 15%; width: 18%; height: 25%; border: 2px solid #f59e0b; background: rgba(245, 158, 11, 0.15); border-radius: 4px; pointer-events: none;">
          <span style="position: absolute; top: -20px; left: -2px; background: #f59e0b; color: #0f172a; font-size: 10px; font-weight: 700; padding: 1px 6px; border-radius: 2px;">Anomaly/Tag: 62.0%</span>
        </div>

        <span style="color: #64748b; font-size: 12px; z-index: 1;">[Live Video Stream / High-Resolution Image Canvas: 1920x1080]</span>
      </div>

      <div style="margin-top: 10px; display: flex; justify-content: space-between; font-size: 11px; color: #94a3b8;">
        <span>Active Detections: <strong id="cv-det-count" style="color:#38bdf8;">3 Objects</strong></span>
        <span>Resolution: 1080p • Color: RGB • TensorRT</span>
      </div>
    </div>

    <!-- Controls & Detections List -->
    <div style="background: #1e293b; padding: 16px; border-radius: 12px; border: 1px solid #334155;">
      <h4 style="margin: 0 0 12px; font-size: 13px; color: #e2e8f0; font-weight: 600;">Detection Controls & Filter Thresholds</h4>

      <div style="margin-bottom: 14px;">
        <div style="display: flex; justify-content: space-between; font-size: 11px; color: #94a3b8; margin-bottom: 4px;">
          <span>Confidence Threshold (IoU: 0.45):</span>
          <strong id="val-cv-conf" style="color: #38bdf8;">0.50</strong>
        </div>
        <input type="range" min="0.10" max="0.95" step="0.05" value="0.50" oninput="updateCVConfidence(this.value);" style="width: 100%; accent-color: #0ea5e9;">
      </div>

      <h5 style="margin: 12px 0 8px; font-size: 12px; color: #cbd5e1;">Detected Object Classes:</h5>
      <div style="overflow-x: auto;">
        <table style="width: 100%; text-align: left; border-collapse: collapse; font-size: 11px;">
          <thead>
            <tr style="border-bottom: 1px solid #334155; color: #94a3b8;">
              <th style="padding: 6px;">ID</th>
              <th style="padding: 6px;">Class</th>
              <th style="padding: 6px;">Confidence</th>
              <th style="padding: 6px;">BBox (x,y,w,h)</th>
            </tr>
          </thead>
          <tbody style="color: #e2e8f0;">
            <tr style="border-bottom: 1px solid #0f172a;"><td style="padding: 6px;">#01</td><td style="padding: 6px; color:#38bdf8;">Primary Object</td><td style="padding: 6px;">96.2%</td><td style="padding: 6px;">[150, 80, 320, 200]</td></tr>
            <tr style="border-bottom: 1px solid #0f172a;"><td style="padding: 6px;">#02</td><td style="padding: 6px; color:#10b981;">Secondary Feature</td><td style="padding: 6px;">84.5%</td><td style="padding: 6px;">[550, 140, 280, 180]</td></tr>
            <tr id="row-obj3"><td style="padding: 6px;">#03</td><td style="padding: 6px; color:#f59e0b;">Anomaly / Tag</td><td style="padding: 6px;">62.0%</td><td style="padding: 6px;">[750, 60, 180, 100]</td></tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</div>

<script>
function updateCVConfidence(val) {{
  document.getElementById('val-cv-conf').innerText = parseFloat(val).toFixed(2);
  var box3 = document.getElementById('bbox-3');
  var row3 = document.getElementById('row-obj3');
  var countEl = document.getElementById('cv-det-count');
  if (parseFloat(val) > 0.62) {{
    if (box3) box3.style.display = 'none';
    if (row3) row3.style.opacity = '0.3';
    if (countEl) countEl.innerText = '2 Objects (1 Filtered)';
  }} else {{
    if (box3) box3.style.display = 'block';
    if (row3) row3.style.opacity = '1.0';
    if (countEl) countEl.innerText = '3 Objects';
  }}
}}
</script>
"""


# ==============================================================================
# 4. INTELLIGENT AUTOMATION / RPA DAG PIPELINE COMPONENT
# ==============================================================================

def render_automation_dag_component(spec, domain_label: str = "Intelligent Automation") -> str:
    """Renders a visual DAG workflow studio with trigger nodes, step-by-step
    execution simulator, and live pipeline telemetry."""
    return f"""
<div class="dag-card" style="margin: 20px 0; background: #0f172a; color: #f8fafc; border: 1px solid #334155; border-radius: 16px; padding: 24px; box-shadow: 0 10px 25px -5px rgba(0,0,0,0.3);">
  <div style="display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 16px; border-bottom: 1px solid #1e293b; padding-bottom: 14px;">
    <div>
      <div style="display: flex; align-items: center; gap: 8px;">
        <span style="background: #10b981; color: white; font-size: 11px; font-weight: 700; padding: 3px 8px; border-radius: 6px; text-transform: uppercase;">Automation DAG</span>
        <h3 style="margin: 0; font-size: 18px; font-weight: 700; color: #fff;">Visual Workflow & Pipeline Orchestrator</h3>
      </div>
      <p style="margin: 4px 0 0; font-size: 13px; color: #94a3b8;">Automate multi-step data pipelines, robotic process triggers, and conditional branch executions.</p>
    </div>
    <div style="display: flex; gap: 8px;">
      <button type="button" id="dag-run-btn" onclick="executeDAGRun();" style="background: #10b981; color: white; border: none; border-radius: 8px; padding: 6px 14px; font-weight: 600; font-size: 12px; cursor: pointer;">▶ Execute Pipeline</button>
    </div>
  </div>

  <!-- DAG Flowchart Diagram -->
  <div style="background: #1e293b; padding: 20px; border-radius: 12px; border: 1px solid #334155; margin-bottom: 16px;">
    <div style="display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; position: relative;">
      <!-- Node 1 -->
      <div id="node-1" class="dag-node" style="flex: 1; min-width: 130px; background: #0f172a; padding: 12px; border-radius: 8px; border: 2px solid #6366f1; text-align: center;">
        <div style="font-size: 10px; color: #818cf8; font-weight: 700;">TRIGGER</div>
        <div style="font-size: 12px; font-weight: 600; margin-top: 4px;">Webhook / Cron</div>
        <div style="font-size: 10px; color: #4ade80; margin-top: 2px;">● Active</div>
      </div>
      <div style="color: #64748b; font-weight: bold;">→</div>

      <!-- Node 2 -->
      <div id="node-2" class="dag-node" style="flex: 1; min-width: 130px; background: #0f172a; padding: 12px; border-radius: 8px; border: 2px solid #334155; text-align: center;">
        <div style="font-size: 10px; color: #94a3b8; font-weight: 700;">TRANSFORM</div>
        <div style="font-size: 12px; font-weight: 600; margin-top: 4px;">Clean & Validate</div>
        <div style="font-size: 10px; color: #94a3b8; margin-top: 2px;">0.12s avg</div>
      </div>
      <div style="color: #64748b; font-weight: bold;">→</div>

      <!-- Node 3 -->
      <div id="node-3" class="dag-node" style="flex: 1; min-width: 130px; background: #0f172a; padding: 12px; border-radius: 8px; border: 2px solid #334155; text-align: center;">
        <div style="font-size: 10px; color: #94a3b8; font-weight: 700;">DECISION / ML</div>
        <div style="font-size: 12px; font-weight: 600; margin-top: 4px;">Inference Rule</div>
        <div style="font-size: 10px; color: #94a3b8; margin-top: 2px;">Threshold: 0.85</div>
      </div>
      <div style="color: #64748b; font-weight: bold;">→</div>

      <!-- Node 4 -->
      <div id="node-4" class="dag-node" style="flex: 1; min-width: 130px; background: #0f172a; padding: 12px; border-radius: 8px; border: 2px solid #334155; text-align: center;">
        <div style="font-size: 10px; color: #94a3b8; font-weight: 700;">ACTION</div>
        <div style="font-size: 12px; font-weight: 600; margin-top: 4px;">Dispatch & Persist</div>
        <div style="font-size: 10px; color: #94a3b8; margin-top: 2px;">DB + Notify</div>
      </div>
    </div>
  </div>

  <!-- Live Execution Stream Terminal -->
  <div style="background: #07090e; padding: 12px; border-radius: 8px; border: 1px solid #334155; font-family: monospace; font-size: 11px; color: #cbd5e1; height: 110px; overflow-y: auto;">
    <div id="dag-log-stream">
      <div style="color: #64748b;">[Ready] Automation engine standing by on event bus. Press "Execute Pipeline" to test.</div>
    </div>
  </div>
</div>

<script>
function executeDAGRun() {{
  var btn = document.getElementById('dag-run-btn');
  var log = document.getElementById('dag-log-stream');
  var n1 = document.getElementById('node-1');
  var n2 = document.getElementById('node-2');
  var n3 = document.getElementById('node-3');
  var n4 = document.getElementById('node-4');
  if (!btn || !log) return;

  btn.disabled = true;
  btn.innerText = 'Running Pipeline...';
  log.innerHTML = '<div style="color: #38bdf8;">[10:14:01] INGEST: Received trigger event payload (HTTP POST /webhook/auto)...</div>';

  setTimeout(function() {{
    if (n2) n2.style.borderColor = '#10b981';
    log.innerHTML += '<div style="color: #4ade80;">[10:14:02] TRANSFORM: Schema validated, normalized 1,240 records cleanly.</div>';
  }}, 400);

  setTimeout(function() {{
    if (n3) n3.style.borderColor = '#10b981';
    log.innerHTML += '<div style="color: #a855f7;">[10:14:03] INFERENCE: Rule passed with score 0.942 — routing to success sink.</div>';
  }}, 800);

  setTimeout(function() {{
    if (n4) n4.style.borderColor = '#10b981';
    log.innerHTML += '<div style="color: #38bdf8;">[10:14:04] COMPLETE: Database commit confirmed, dispatch notification emitted. (Duration: 0.82s)</div>';
    btn.disabled = false;
    btn.innerText = '▶ Re-Run Pipeline';
  }}, 1200);
}}
</script>
"""


# ==============================================================================
# 5. API TESTING / DEVELOPER CONSOLE COMPONENT
# ==============================================================================

def render_api_console_component(spec, domain_label: str = "Backend API") -> str:
    """Renders an interactive Swagger/Postman API tester with endpoint dropdown,
    request body editor, and live simulated response viewer."""
    return f"""
<div class="api-console-card" style="margin: 20px 0; background: #0f172a; color: #f8fafc; border: 1px solid #334155; border-radius: 16px; padding: 24px; box-shadow: 0 10px 25px -5px rgba(0,0,0,0.3);">
  <div style="display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 16px; border-bottom: 1px solid #1e293b; padding-bottom: 14px;">
    <div>
      <div style="display: flex; align-items: center; gap: 8px;">
        <span style="background: #f59e0b; color: #0f172a; font-size: 11px; font-weight: 700; padding: 3px 8px; border-radius: 6px; text-transform: uppercase;">API Studio</span>
        <h3 style="margin: 0; font-size: 18px; font-weight: 700; color: #fff;">Interactive REST API Test Console</h3>
      </div>
      <p style="margin: 4px 0 0; font-size: 13px; color: #94a3b8;">Execute endpoints, inspect request headers, and verify JSON responses in real-time.</p>
    </div>
    <div style="display: flex; gap: 8px;">
      <span style="font-size: 12px; background: #1e293b; color: #4ade80; padding: 4px 10px; border-radius: 20px; border: 1px solid #334155;">Base URL: http://localhost:8000/api/v1</span>
    </div>
  </div>

  <div style="background: #1e293b; padding: 14px; border-radius: 10px; border: 1px solid #334155; margin-bottom: 16px; display: flex; gap: 10px; align-items: center;">
    <select id="api-method" style="background: #10b981; color: white; font-weight: 700; border: none; border-radius: 6px; padding: 8px 12px; font-size: 12px;">
      <option value="POST">POST</option>
      <option value="GET">GET</option>
      <option value="PUT">PUT</option>
      <option value="DELETE">DELETE</option>
    </select>
    <select id="api-path" onchange="updateApiConsoleSample(this.value);" style="flex: 1; background: #0f172a; color: #f8fafc; border: 1px solid #475569; border-radius: 6px; padding: 8px 12px; font-size: 12px; font-family: monospace;">
      <option value="/predict">/predict — Execute model inference</option>
      <option value="/records">/records — Query domain entities</option>
      <option value="/pipeline/run">/pipeline/run — Trigger automated workflow</option>
      <option value="/health">/health — System liveness & readiness check</option>
    </select>
    <button type="button" onclick="sendApiConsoleRequest();" style="background: #6366f1; color: white; border: none; border-radius: 6px; padding: 8px 18px; font-weight: 600; font-size: 12px; cursor: pointer;">Send Request</button>
  </div>

  <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 16px;">
    <!-- Request Body -->
    <div>
      <label style="display: block; font-size: 11px; color: #94a3b8; margin-bottom: 4px;">Request Payload (JSON):</label>
      <textarea id="api-request-body" rows="6" style="width: 100%; background: #07090e; color: #38bdf8; border: 1px solid #334155; border-radius: 8px; padding: 10px; font-family: monospace; font-size: 11px; resize: none;">{{\n  "features": [65.0, 4.2, 18.0],\n  "algorithm": "xgboost",\n  "return_probabilities": true\n}}</textarea>
    </div>

    <!-- Response -->
    <div>
      <div style="display: flex; justify-content: space-between; font-size: 11px; color: #94a3b8; margin-bottom: 4px;">
        <span>Response Body:</span>
        <strong id="api-res-status" style="color: #4ade80;">200 OK • 1.2ms</strong>
      </div>
      <pre id="api-response-body" style="margin: 0; background: #07090e; color: #4ade80; border: 1px solid #334155; border-radius: 8px; padding: 10px; font-family: monospace; font-size: 11px; height: 112px; overflow-y: auto;">{{\n  "status": "success",\n  "prediction": 384250.0,\n  "confidence": 0.946,\n  "model_version": "v2.1"\n}}</pre>
    </div>
  </div>
</div>

<script>
function updateApiConsoleSample(path) {{
  var b = document.getElementById('api-request-body');
  var m = document.getElementById('api-method');
  if (!b || !m) return;
  if (path === '/predict') {{
    m.value = 'POST';
    b.value = JSON.stringify({{"features": [65.0, 4.2, 18.0], "algorithm": "xgboost", "return_probabilities": true}}, null, 2);
  }} else if (path === '/records') {{
    m.value = 'GET';
    b.value = JSON.stringify({{"limit": 10, "offset": 0, "filter": "active"}}, null, 2);
  }} else if (path === '/pipeline/run') {{
    m.value = 'POST';
    b.value = JSON.stringify({{"trigger": "manual", "priority": "high", "async": true}}, null, 2);
  }} else if (path === '/health') {{
    m.value = 'GET';
    b.value = '{{}}';
  }}
}}

function sendApiConsoleRequest() {{
  var path = document.getElementById('api-path')?.value || '/predict';
  var status = document.getElementById('api-res-status');
  var res = document.getElementById('api-response-body');
  if (status) status.innerText = '200 OK • ' + (Math.random() * 2 + 1).toFixed(1) + 'ms';
  if (res) {{
    if (path === '/predict') {{
      res.innerText = JSON.stringify({{"status": "success", "prediction": 384250.0, "confidence": 0.946, "model": "xgboost_v2.1", "timestamp": new Date().toISOString()}}, null, 2);
    }} else if (path === '/health') {{
      res.innerText = JSON.stringify({{"status": "ok", "service": "agentforge-runtime", "database": "connected", "latency_ms": 1.1}}, null, 2);
    }} else {{
      res.innerText = JSON.stringify({{"status": "success", "data": [{{"id": 1, "name": "Sample Record", "active": true}}], "total": 1}}, null, 2);
    }}
  }}
}}
</script>
"""
