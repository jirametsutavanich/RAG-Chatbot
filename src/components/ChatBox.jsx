// src/components/ChatBox.jsx
import { useState } from "react";
import axios from "axios";

export default function ChatBox() {
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");

  const handleAsk = async () => {
    const res = await axios.post("http://localhost:8000/query", { question });
    setAnswer(res.data.answer);
  };

  return (
    <div className="p-4 border rounded-xl shadow bg-gray-50 w-[500px] mx-auto mt-6">
      <h2 className="text-xl font-semibold mb-3">Ask a Question</h2>
      <textarea
        value={question}
        onChange={(e) => setQuestion(e.target.value)}
        placeholder="พิมพ์คำถามของคุณที่นี่..."
        className="w-full p-2 border rounded mb-3"
      />
      <button
        onClick={handleAsk}
        className="bg-green-500 text-white px-4 py-2 rounded hover:bg-green-600"
      >
        Ask
      </button>
      {answer && (
        <div className="mt-3 p-3 bg-white rounded border">
          <strong>Answer:</strong>
          <p>{answer}</p>
        </div>
      )}
    </div>
  );
}