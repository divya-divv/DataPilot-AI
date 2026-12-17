import { useState } from "react";
import {
  Upload, Database, Sparkles, Download, Activity,
  AlertTriangle, FileSpreadsheet, History, Brain,
  BarChart3, RefreshCcw, ShieldCheck, Eye, Trash2
} from "lucide-react";
import {
  BarChart, Bar, XAxis, YAxis, Tooltip,
  ResponsiveContainer
} from "recharts";
import "./App.css";
import Auth from "./Auth.jsx";

const API = import.meta.env.VITE_API_URL || "https://datapilot-ai-4kix.onrender.com";

export default function App() {
  const [file, setFile] = useState(null);
  const [data, setData] = useState(null);
  const [analysis, setAnalysis] = useState(null);
  const [result, setResult] = useState(null);
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);
  const [activeSection, setActiveSection] = useState("Dashboard");
  const [auth, setAuth] = useState(() => {
    const token = localStorage.getItem("datapilot_token");
    return token ? {
      access_token: token,
      name: localStorage.getItem("datapilot_name") || ""
    } : null;
  });

  function handleAuthenticated(session) {
    localStorage.setItem("datapilot_token", session.access_token);
    localStorage.setItem("datapilot_name", session.name || "");
    setAuth(session);
  }

  async function logout() {
    try {
      if (auth?.access_token) {
        await fetch(`${API}/auth/logout`, {
          method: "POST",
          headers: { Authorization: `Bearer ${auth.access_token}` }
        });
      }
    } finally {
      localStorage.removeItem("datapilot_token");
      localStorage.removeItem("datapilot_name");
      setAuth(null);
      setData(null);
      setAnalysis(null);
      setResult(null);
      setMessage("");
    }
  }

  async function request(path, method = "GET") {
    const response = await fetch(`${API}${path}`, {
      method,
      headers: { Authorization: `Bearer ${auth?.access_token || ""}` }
    });
    const json = await response.json();

    if (!response.ok) {
      throw new Error(json.detail || "Request failed");
    }

    return json;
  }

  async function execute(label, path, method = "GET") {
    if (!data) return;

    setLoading(true);
    setMessage(`${label}...`);
    setResult(null);

    try {
      const response = await request(
        `/${path.replace(/^\/+/, "")}`,
        method
      );

      setResult(response);
      setMessage(`${label} completed successfully.`);
    } catch (error) {
      setMessage(error.message);
    } finally {
      setLoading(false);
    }
  }

  async function downloadDataset() {
    if (!data) return;
    try {
      const response = await fetch(`${API}/download/${data.dataset_id}`, {
        headers: { Authorization: `Bearer ${auth?.access_token || ""}` }
      });
      if (!response.ok) throw new Error("Dataset download failed.");
      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "datapilot_cleaned_dataset.csv";
      link.click();
      window.URL.revokeObjectURL(url);
    } catch (error) {
      setMessage(error.message);
    }
  }

  async function uploadFile() {
    if (!file) {
      setMessage("Please select a dataset first.");
      return;
    }

    const form = new FormData();
    form.append("file", file);

    setLoading(true);
    setMessage("Uploading dataset...");

    try {
      const response = await fetch(`${API}/upload`, {
        method: "POST",
        headers: { Authorization: `Bearer ${auth?.access_token || ""}` },
        body: form
      });

      const json = await response.json();

      if (!response.ok) {
        throw new Error(json.detail || "Upload failed");
      }

      setData(json);
      setAnalysis(null);
      setResult(null);
      setMessage("Dataset uploaded successfully.");
    } catch (error) {
      setMessage(error.message);
    } finally {
      setLoading(false);
    }
  }

  async function analyzeData() {
    if (!data) return;

    setLoading(true);

    try {
      const json = await request(`/analyze/${data.dataset_id}`);
      setAnalysis(json);
      setMessage("Dataset analysis completed.");
    } catch (error) {
      setMessage(error.message);
    } finally {
      setLoading(false);
    }
  }


  async function downloadReport() {
    if (!data) return;

    setLoading(true);
    setMessage("Generating PDF quality report...");

    try {
      const response = await fetch(
        `${API}/quality-report/${data.dataset_id}`,
        { headers: { Authorization: `Bearer ${auth?.access_token || ""}` } }
      );

      if (!response.ok) {
        const error = await response.json();
        throw new Error(error.detail || "Report generation failed");
      }

      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement("a");

      link.href = url;
      link.download = `DataPilot_Quality_Report_${data.dataset_id}.pdf`;
      link.click();

      window.URL.revokeObjectURL(url);
      setMessage("PDF report downloaded successfully.");
    } catch (error) {
      setMessage(error.message);
    } finally {
      setLoading(false);
    }
  }
  const id = data?.dataset_id;

  const features = [
    {
      title: "Smart Error Locator",
      description: "Identify dataset errors and their locations.",
      icon: AlertTriangle,
      action: () => execute("Loading dataset issues", `issues/${id}`)
    },
    {
      title: "AI Cleaning Recommendations",
      description: "Get suggested corrections for detected issues.",
      icon: Sparkles,
      action: () => execute("Generating recommendations", `recommendations/${id}`)
    },
    {
      title: "Cleaning Preview",
      description: "Preview proposed changes before approval.",
      icon: Eye,
      action: () => execute("Generating cleaning preview", `cleaning-preview/${id}`, "POST")
    },
    {
      title: "Approve Cleaning",
      description: "Apply the proposed cleaning changes.",
      icon: ShieldCheck,
      action: () => execute("Approving cleaning", `approve-cleaning/${id}`, "POST")
    },
    {
      title: "Reject Preview",
      description: "Discard proposed changes.",
      icon: Trash2,
      action: () => execute("Rejecting preview", `cleaning-preview/${id}`, "DELETE")
    },
    {
      title: "Undo Cleaning",
      description: "Restore the saved original dataset.",
      icon: RefreshCcw,
      action: () => execute("Restoring original dataset", `undo-cleaning/${id}`, "POST")
    },
    {
      title: "Version History",
      description: "View saved dataset versions.",
      icon: History,
      action: () => execute("Loading version history", `versions/${id}`)
    },
    {
      title: "Save Version",
      description: "Create a new dataset snapshot.",
      icon: Database,
      action: () => execute("Saving dataset version", `versions/${id}/snapshot`, "POST")
    },
    {
      title: "Advanced Data Profiling",
      description: "Explore statistics and correlations.",
      icon: BarChart3,
      action: () => execute("Profiling dataset", `profile/${id}`)
    },
    {
      title: "ML Anomaly Detection",
      description: "Identify unusual numerical records.",
      icon: Brain,
      action: () => execute("Detecting anomalies", `anomalies/${id}`)
    },
    {
      title: "Quality Monitoring",
      description: "Check current dataset quality metrics.",
      icon: Activity,
      action: () => execute("Monitoring dataset", `monitor/${id}`, "POST")
    },
    {
      title: "Monitoring History",
      description: "View previous monitoring checks.",
      icon: History,
      action: () => execute("Loading monitoring history", `monitor/${id}/history`)
    }
,
    {
      title: "Dataset Quality Score",
      description: "Calculate dataset quality from 0 to 100.",
      icon: ShieldCheck,
      action: () => execute("Calculating quality score", `quality-score/${id}`)
    },
    {
      title: "AI Data Consistency Checker",
      description: "Identify inconsistent data formats and values.",
      icon: Eye,
      action: () => execute("Checking data consistency", `consistency/${id}`)
    },
    {
      title: "Smart Data Transformation",
      description: "Automatically standardize dataset values.",
      icon: RefreshCcw,
      action: () => {
        if (window.confirm("Apply smart transformations to this dataset?")) {
          execute("Transforming dataset", `transform/${id}`, "POST");
        }
      }
    },
    {
      title: "Duplicate Intelligence",
      description: "Identify duplicate records and groups.",
      icon: Database,
      action: () => execute("Detecting duplicates", `duplicate-intelligence/${id}`)
    },
    {
      title: "AI Column Insights",
      description: "Explore detailed column statistics and patterns.",
      icon: Brain,
      action: () => execute("Generating column insights", `column-insights/${id}`)
    },
    {
      title: "PDF Quality Report",
      description: "Generate and download a professional PDF report.",
      icon: Download,
      action: () => downloadReport()
    },
    {
      title: "Dataset Comparison",
      description: "Compare this dataset with another uploaded dataset.",
      icon: BarChart3,
      action: () => {
        const secondId = window.prompt("Enter the second dataset ID:");
        if (secondId && secondId.trim()) {
          execute(
            "Comparing datasets",
            `compare/${id}/${encodeURIComponent(secondId.trim())}`
          );
        }
      }
    },  ];

  if (!auth?.access_token) {
    return <Auth onAuthenticated={handleAuthenticated} />;
  }

  return (
    <div className="app">
      <style>{`
        .feature-grid {
          display: grid;
          grid-template-columns: repeat(auto-fit,minmax(230px,1fr));
          gap: 16px;
          margin: 22px 0;
        }
        .feature-card {
          background: white;
          border: 1px solid #e8eaf2;
          border-radius: 13px;
          padding: 19px;
          text-align: left;
          cursor: pointer;
          transition: .2s;
          color: #25253a;
        }
        .feature-card:hover {
          transform: translateY(-3px);
          border-color: #7463dc;
          box-shadow: 0 7px 22px #24204d12;
        }
        .feature-card svg { color: #7463dc; margin-bottom: 12px; }
        .feature-card strong { display:block; margin-bottom:8px; }
        .feature-card span { color:#77788c; font-size:13px; }
        .result-panel {
          background:white;
          padding:22px;
          border-radius:13px;
          border:1px solid #e8eaf2;
          margin:20px 0;
          overflow:auto;
        }
        .result-panel pre {
          white-space:pre-wrap;
          overflow-wrap:anywhere;
          font-size:12px;
          line-height:1.6;
        }
        .section-title { margin-top:30px; }
        .message { overflow-wrap:anywhere; }
        @media(max-width:700px) {
          .sidebar { display:none !important; }
          .main { margin:0 !important; padding:18px !important; }
        }
      `}</style>

      <aside className="sidebar">
        <h2>
          <Database /> DataPilot <span>AI</span>
        </h2>

        <p>WORKSPACE</p>

        <div className="nav active">
          <Activity /> Dashboard
        </div>

        <div className="nav">
          <FileSpreadsheet /> Dataset Analysis
        </div>

        <div className="nav">
          <Sparkles /> AI Cleaning
        </div>

        <div className="nav">
          <Brain /> ML Intelligence
        </div>

        <div className="nav">
          <History /> Version Control
        </div>

        <div className="side-footer">
          INTELLIGENT DATA PLATFORM
          <br />
          VERSION 2.2.0
        </div>
      </aside>

      <main className="main">
        <header>
          <div>
            <small>DATA INTELLIGENCE PLATFORM</small>
            <h1>{activeSection}</h1>
            <p>Clean, analyze and improve your datasets with AI.</p>
          <button onClick={logout} className="logout-button">Sign Out</button>
          </div>

          <div className="online">&#9679; System Online</div>
        </header>

        <section className="hero">
          <div>
            <span className="badge">&#10022; SMART DATA INTELLIGENCE</span>
            <h2>
              Turn raw data into
              <br />
              <span>quality data.</span>
            </h2>
            <p>
              Discover data issues, receive intelligent suggestions
              and improve dataset quality.
            </p>
          </div>

          <Database className="hero-icon" />
        </section>

        <section className="upload-card">
          <h3><Upload /> Upload Dataset</h3>

          <label className="dropzone">
            <Upload size={32} />
            <strong>{file ? file.name : "Choose your dataset"}</strong>
            <span>CSV, XLSX or XLS files supported</span>

            <input
              type="file"
              accept=".csv,.xlsx,.xls"
              onChange={e => setFile(e.target.files[0])}
            />
          </label>

          <button
            className="primary"
            onClick={uploadFile}
            disabled={loading}
          >
            <Upload size={17} />
            {loading ? "Processing..." : "Upload Dataset"}
          </button>

          {message && <p className="message">{message}</p>}
        </section>

        {data && (
          <>
            <section className="heading">
              <div>
                <small>DATASET OVERVIEW</small>
                <h2>{data.filename}</h2>
              </div>

              <button
                className="secondary"
                onClick={analyzeData}
                disabled={loading}
              >
                Analyze Dataset
              </button>
            </section>

            <section className="stats">
              <div className="stat">
                <Database />
                <span>Total Rows</span>
                <strong>{data.rows}</strong>
              </div>

              <div className="stat">
                <FileSpreadsheet />
                <span>Total Columns</span>
                <strong>{data.columns}</strong>
              </div>

              <div className="stat">
                <AlertTriangle />
                <span>Missing Values</span>
                <strong>{data.missing_values}</strong>
              </div>

              <div className="stat">
                <Activity />
                <span>Duplicate Rows</span>
                <strong>{data.duplicate_rows}</strong>
              </div>
            </section>

            {analysis && (
              <section className="analysis">
                <div className="panel">
                  <small>DATA QUALITY SCORE</small>

                  <div className="score">
                    {analysis.quality_score}
                    <small>/100</small>
                  </div>

                  <p>Overall dataset quality</p>

                  <div className="progress">
                    <div
                      style={{
                        width: `${analysis.quality_score}%`
                      }}
                    />
                  </div>

                  <h3><Sparkles /> AI Suggestions</h3>

                  {(analysis.suggestions || []).map((s, i) => (
                    <p key={i}>&#8226; {s}</p>
                  ))}
                </div>

                <div className="panel">
                  <small>DATA QUALITY ISSUES</small>
                  <h3>Issue Distribution</h3>

                  <ResponsiveContainer width="100%" height={240}>
                    <BarChart data={[
                      {
                        name: "Missing",
                        value: data.missing_values
                      },
                      {
                        name: "Duplicates",
                        value: data.duplicate_rows
                      }
                    ]}>
                      <XAxis dataKey="name" />
                      <YAxis allowDecimals={false} />
                      <Tooltip />
                      <Bar
                        dataKey="value"
                        fill="#7463dc"
                        radius={[5, 5, 0, 0]}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </section>
            )}

            <h2 className="section-title">
              Intelligent Data Operations
            </h2>

            <p>
              Access the advanced analysis, cleaning and monitoring tools.
            </p>

            <section className="feature-grid">
              {features.map((feature, index) => {
                const Icon = feature.icon;

                return (
                  <button
                    className="feature-card"
                    key={index}
                    onClick={feature.action}
                    disabled={loading}
                  >
                    <Icon size={25} />
                    <strong>{feature.title}</strong>
                    <span>{feature.description}</span>
                  </button>
                );
              })}
            </section>

            <section className="panel preview">
              <h3><FileSpreadsheet /> Dataset Preview</h3>

              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      {data.column_names.map(column => (
                        <th key={column}>{column}</th>
                      ))}
                    </tr>
                  </thead>

                  <tbody>
                    {data.preview.map((row, index) => (
                      <tr key={index}>
                        {data.column_names.map(column => (
                          <td key={column}>
                            {row[column] ?? "\u2014"}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>

            <section className="actions">
              <div>
                <h3>Download Your Dataset</h3>
                <p>Export your cleaned dataset as a CSV file.</p>
              </div>

              <button
                className="secondary"
                onClick={downloadDataset}
              >
                <Download /> Download CSV
              </button>
            </section>

            {result && (
              <section className="result-panel">
                <h3>Operation Results</h3>

                <pre>
                  {JSON.stringify(result, null, 2)}
                </pre>
              </section>
            )}
          </>
        )}

        <footer>
          DataPilot AI &#183; Intelligent Dataset Intelligence Platform &#183; 2.2.0
        </footer>
      </main>
    </div>
  );
}

