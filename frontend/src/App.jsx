import { useRef, useState } from "react";
import InvoiceResults from "./InvoiceResults";
import "./App.css";

const API_URL = "http://localhost:8000";

export default function App() {
  const [file, setFile] = useState(null);
  const [invoice, setInvoice] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const fileInputRef = useRef(null);

  const handleFileChange = (event) => {
    const selected = event.target.files?.[0] ?? null;
    setFile(selected);
    setInvoice(null);
    setError(null);
  };

  const handleUpload = async () => {
    if (!file) return;

    setLoading(true);
    setError(null);
    setInvoice(null);

    const formData = new FormData();
    formData.append("file", file);

    try {
      const response = await fetch(`${API_URL}/upload`, {
        method: "POST",
        body: formData,
      });

      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || "Failed to process invoice");
      }

      setInvoice(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleReset = () => {
    setFile(null);
    setInvoice(null);
    setError(null);
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  return (
    <div className="app">
      <header className="app-header">
        <h1>Bill Scrapper</h1>
        <p>Upload an invoice (PDF or image) to extract product details.</p>
      </header>

      <div className="upload-card">
        <input
          ref={fileInputRef}
          type="file"
          accept=".pdf,.png,.jpg,.jpeg,.webp,.bmp,.tiff"
          onChange={handleFileChange}
        />
        <div className="upload-actions">
          <button onClick={handleUpload} disabled={!file || loading}>
            {loading ? "Scanning..." : "Scan Invoice"}
          </button>
          <button onClick={handleReset} disabled={loading} className="secondary">
            Reset
          </button>
        </div>
      </div>

      {error && <p className="error">{error}</p>}

      {invoice && <InvoiceResults invoice={invoice} />}
    </div>
  );
}
