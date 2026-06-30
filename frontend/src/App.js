import { useMemo, useState } from "react";
import axios from "axios";
import "./App.css";

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;
const SOURCE_TABS = ["recruiter_csv", "ats_json", "resume", "notes"];
const RESULT_TABS = ["output", "canonical", "provenance"];

const SOURCE_LABELS = {
  recruiter_csv: "Recruiter CSV",
  ats_json: "ATS JSON",
  resume: "Resume",
  notes: "Recruiter Notes",
};

function App() {
  const [sources, setSources] = useState({
    recruiter_csv: "",
    ats_json: "",
    resume: "",
    notes: "",
  });
  const [activeSourceTab, setActiveSourceTab] = useState("recruiter_csv");
  const [activeResultTab, setActiveResultTab] = useState("output");
  const [useCustomConfig, setUseCustomConfig] = useState(false);
  const [customConfig, setCustomConfig] = useState("");
  const [result, setResult] = useState({});
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const setSource = (key, value) => {
    setSources((prev) => ({ ...prev, [key]: value }));
  };

  const clearAll = () => {
    setSources({ recruiter_csv: "", ats_json: "", resume: "", notes: "" });
    setCustomConfig("");
    setResult({});
    setError("");
  };

  const loadSamples = async () => {
    setError("");
    try {
      const response = await axios.get(`${API}/samples`);
      const data = response.data || {};
      setSources({
        recruiter_csv: data.recruiter_csv || "",
        ats_json: data.ats_json || "",
        resume: data.resume || "",
        notes: data.notes || "",
      });
      setCustomConfig(data.custom_config || "");
    } catch (e) {
      setError("Could not load samples from backend.");
    }
  };

  const runTransform = async () => {
    setLoading(true);
    setError("");
    try {
      const payload = {
        recruiter_csv: sources.recruiter_csv || null,
        ats_json: sources.ats_json || null,
        resume: sources.resume || null,
        notes: sources.notes || null,
      };

      if (useCustomConfig && customConfig.trim()) {
        payload.config = JSON.parse(customConfig);
      }

      const response = await axios.post(`${API}/transform`, payload);
      setResult(response.data);
      setActiveResultTab("output");
    } catch (e) {
      const msg =
        e?.response?.data?.detail ||
        e?.message ||
        "Failed to run transformation. Check backend and input format.";
      setError(typeof msg === "string" ? msg : JSON.stringify(msg, null, 2));
    } finally {
      setLoading(false);
    }
  };

  const outputPanel = useMemo(() => {
    if (!Object.keys(result).length) {
      return "Run the pipeline to see transformed output here.";
    }
    if (activeResultTab === "canonical") {
      return JSON.stringify(result.canonical ?? {}, null, 2);
    }
    if (activeResultTab === "provenance") {
      return JSON.stringify(result.canonical?.provenance ?? [], null, 2);
    }
    return JSON.stringify(result.output ?? {}, null, 2);
  }, [result, activeResultTab]);

  return (
    <div className="page">
      <div className="topbar">
        <h1>Multi-Source Candidate Transformer</h1>
        <div className="actions">
          <button className="ghost" onClick={loadSamples}>Load Samples</button>
          <button className="ghost" onClick={clearAll}>Clear</button>
        </div>
      </div>

      <div className="sourceTabs">
        {SOURCE_TABS.map((tab) => (
          <button
            key={tab}
            className={`tab ${activeSourceTab === tab ? "active" : ""}`}
            onClick={() => setActiveSourceTab(tab)}
          >
            {SOURCE_LABELS[tab]}
          </button>
        ))}
      </div>

      <textarea
        className="editor"
        value={sources[activeSourceTab]}
        onChange={(e) => setSource(activeSourceTab, e.target.value)}
        placeholder={`Paste ${SOURCE_LABELS[activeSourceTab]} content`}
      />

      <div className="configRow">
        <label className="checkboxLine">
          <input
            type="checkbox"
            checked={useCustomConfig}
            onChange={(e) => setUseCustomConfig(e.target.checked)}
          />
          Custom output config
        </label>
        <span className="hint">reshape, rename, normalize</span>
      </div>

      {useCustomConfig ? (
        <textarea
          className="editor config"
          value={customConfig}
          onChange={(e) => setCustomConfig(e.target.value)}
          placeholder='{"fields":[{"path":"full_name","type":"string"}]}'
        />
      ) : null}

      <button className="runBtn" onClick={runTransform} disabled={loading}>
        {loading ? "Running..." : "Run Pipeline"}
      </button>

      {error ? <pre className="error">{error}</pre> : null}

      <div className="resultTabs">
        {RESULT_TABS.map((tab) => (
          <button
            key={tab}
            className={`tab ${activeResultTab === tab ? "active" : ""}`}
            onClick={() => setActiveResultTab(tab)}
          >
            {tab}
          </button>
        ))}
      </div>

      <div className="output">
        <pre>{outputPanel}</pre>
      </div>

      <div className="pipelineLine">
        detect - extract - normalize - merge - confidence - project - validate
      </div>
      <div className="meta">
        {result?.sources_used?.length ? (
          <span>Sources used: {result.sources_used.join(", ")}</span>
        ) : (
          <span>Ready.</span>
        )}
        {typeof result?.ok === "boolean" ? (
          <span className={result.ok ? "ok" : "bad"}>{result.ok ? "OK" : "ERROR"}</span>
        ) : null}
      </div>
    </div>
  );
}

export default App;
