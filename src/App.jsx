import React, { useState } from "react";
import axios from "axios";

export default function App() {
  const [file, setFile] = useState(null);
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [uploadMsg, setUploadMsg] = useState("");

  const handleFileChange = (e) => {
    setFile(e.target.files[0]);
    setUploadMsg("");
  };

  const handleUpload = async () => {
    if (!file) {
      alert("Please select a file first!");
      return;
    }
    const formData = new FormData();
    formData.append("file", file);

    try {
      const res = await axios.post("http://127.0.0.1:8000/upload", formData, {
        headers: {
          "Content-Type": "multipart/form-data",
        },
      });
      setUploadMsg(res.data.message);
    } catch (error) {
      setUploadMsg("Upload failed: " + (error.response?.data?.detail || error.message));
    }
  };

  const handleAsk = async () => {
    if (!question.trim()) {
      alert("Please enter a question!");
      return;
    }

    try {
      const res = await axios.post("http://127.0.0.1:8000/query", {
        question: question,
        top_k: 5,
      });
      setAnswer(res.data.answer);
    } catch (error) {
      setAnswer("Failed to get answer: " + (error.response?.data?.detail || error.message));
    }
  };

  return (
    <div style={{ maxWidth: 600, margin: "auto", padding: 20 }}>
      <h2>Upload Document</h2>
      <input type="file" onChange={handleFileChange} />
      <button onClick={handleUpload} style={{ marginLeft: 10 }}>
        Upload
      </button>
      <div>{uploadMsg}</div>

      <h2>Ask a Question</h2>
      <input
        type="text"
        value={question}
        onChange={(e) => setQuestion(e.target.value)}
        placeholder="Type your question here..."
        style={{ width: "80%" }}
      />
      <button onClick={handleAsk} style={{ marginLeft: 10 }}>
        Ask
      </button>
      <div style={{ marginTop: 20, whiteSpace: "pre-wrap" }}>{answer}</div>
    </div>
  );
}
