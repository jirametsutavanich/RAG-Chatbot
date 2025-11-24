// src/components/FileUploader.jsx
import { useState } from "react";
import axios from "axios";

export default function FileUploader() {
  const [file, setFile] = useState(null);
  const [status, setStatus] = useState("");

  const handleUpload = async () => {
    const formData = new FormData();
    formData.append("file", file);
    setStatus("Uploading...");

    try {
      const res = await axios.post("http://localhost:8000/upload", formData);
      setStatus(`✅ Uploaded & Processed: ${res.data.message}`);
    } catch (err) {
      setStatus("❌ Error: " + err.message);
    }
  };

  return (
    <div className="p-4 border rounded-xl shadow bg-gray-50 w-[400px] mx-auto">
      <h2 className="text-xl font-semibold mb-3">Upload Document</h2>
      <input type="file" onChange={(e) => setFile(e.target.files[0])} />
      <button
        className="mt-3 bg-blue-500 text-white px-4 py-2 rounded hover:bg-blue-600"
        onClick={handleUpload}
      >
        Upload
      </button>
      <p className="mt-2 text-sm text-gray-700">{status}</p>
    </div>
  );
}