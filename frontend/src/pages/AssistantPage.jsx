import { useEffect, useRef, useState } from 'react';
import { askAssistant, getApiErrorMessage } from '../services/api';

const SUGGESTED_QUESTIONS = [
  'What objects were detected today?',
  'Were any people observed near the main gate?',
  'Summarise suspicious activities.',
  'How many vehicles appeared?',
  'What security alerts were generated?',
  'Show repeated vehicle observations.',
];

export default function AssistantPage({ onSelectFrame }) {
  const [messages, setMessages] = useState([
    {
      id: 'welcome',
      role: 'assistant',
      text:
        'Ask me about indexed DroneGuard AI observations, detected objects, repeated vehicle patterns, or security alerts. All answers are grounded strictly in your SQLite database.',
      refs: null,
    },
  ]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');
  const bottomRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, sending]);

  const sendQuestion = async (rawQuestion) => {
    const question = rawQuestion.trim();
    if (!question || sending) return;

    setError('');
    setInput('');
    setMessages((prev) => [
      ...prev,
      { id: `u-${Date.now()}`, role: 'user', text: question },
    ]);
    setSending(true);

    try {
      const response = await askAssistant(question);
      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: 'assistant',
          text: response.answer,
          refs: {
            frameIds: response.referenced_frame_ids || [],
            alertIds: response.referenced_alert_ids || [],
            modelUsed: response.model_used,
            observationsCount: response.observations_count,
            alertsCount: response.alerts_count,
          },
        },
      ]);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to get a response from the AI assistant.'));
    } finally {
      setSending(false);
    }
  };

  const handleSubmit = (event) => {
    event.preventDefault();
    sendQuestion(input);
  };

  return (
    <div>
      <header className="page-header">
        <div>
          <h1 className="page-title">AI Security Assistant</h1>
          <p className="page-subtitle">
            Ask questions about recorded SQLite observations and alerts powered by Gemini.
          </p>
        </div>
      </header>

      {error ? <div className="banner banner--error">{error}</div> : null}

      <div className="assistant-panel">
        <div className="prompt-suggestions">
          {SUGGESTED_QUESTIONS.map((q) => (
            <button
              key={q}
              type="button"
              className="chip chip-btn"
              disabled={sending}
              onClick={() => sendQuestion(q)}
            >
              {q}
            </button>
          ))}
        </div>

        <div className="chat-messages">
          {messages.map((msg) => (
            <div key={msg.id} className={`chat-bubble chat-bubble--${msg.role}`}>
              <div>{msg.text}</div>
              {msg.refs ? (
                <div className="chat-meta">
                  <div>
                    Grounded in {msg.refs.observationsCount} frame(s) &amp; {msg.refs.alertsCount}{' '}
                    alert(s) · Model: <span className="mono">{msg.refs.modelUsed}</span>
                  </div>
                  {msg.refs.frameIds.length > 0 ? (
                    <div className="chip-list">
                      {msg.refs.frameIds.map((fid) => (
                        <button
                          key={fid}
                          type="button"
                          className="chip chip-btn mono"
                          onClick={() => onSelectFrame(fid)}
                        >
                          {fid}
                        </button>
                      ))}
                    </div>
                  ) : null}
                  {msg.refs.alertIds.length > 0 ? (
                    <div className="chip-list">
                      {msg.refs.alertIds.map((aid) => (
                        <span key={aid} className="chip mono">
                          Alert #{aid}
                        </span>
                      ))}
                    </div>
                  ) : null}
                </div>
              ) : null}
            </div>
          ))}

          {sending ? (
            <div className="chat-bubble chat-bubble--assistant" style={{ color: 'var(--muted)' }}>
              Reviewing SQLite observations and alerts...
            </div>
          ) : null}
          <div ref={bottomRef} />
        </div>

        <form className="chat-input-row" onSubmit={handleSubmit}>
          <input
            type="text"
            className="chat-input"
            placeholder="Ask about detected objects, timestamps, restricted zones, or alerts..."
            value={input}
            onChange={(e) => setInput(e.target.value)}
            disabled={sending}
          />
          <button type="submit" className="btn btn-primary" disabled={sending || !input.trim()}>
            {sending ? 'Thinking...' : 'Send'}
          </button>
        </form>
      </div>
    </div>
  );
}
