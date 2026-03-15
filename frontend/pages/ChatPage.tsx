
import React, { useState, useEffect, useRef } from 'react';
import PromptInputBox from '../components/PromptInputBox';
import VoiceAssistant from '../components/VoiceAssistant';
import { Message, Source } from '../types';
import { streamRagApi } from '../services/geminiService';
import { Trash2, Download, Eye, FileText, Info, Loader2, Sparkles, Mic, Library, MessageSquareQuote } from 'lucide-react';
import { TextGenerateEffect } from '../components/ui/text-generate-effect';
import { useNotifications } from '../lib/NotificationContext';
import { useLocation } from 'react-router-dom';

const ChatPage: React.FC = () => {
  const [messages, setMessages] = useState<Message[]>([]);
  const [activeSources, setActiveSources] = useState<Source[]>([]);
  const [availableDocs, setAvailableDocs] = useState<any[]>([]); // New state for sidebar KB
  const [isLoading, setIsLoading] = useState(false);
  const [isVoiceMode, setIsVoiceMode] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);
  const { addNotification } = useNotifications();
  const location = useLocation();
  const isMounted = useRef(true);

  useEffect(() => {
    isMounted.current = true;
    return () => { isMounted.current = false; };
  }, []);

  useEffect(() => {
    setMessages([{
      id: 'welcome',
      role: 'assistant',
      content: "Hi! Ask me about company registration, GST filing, taxation, funding rules (FDI/SEBI), and startup compliance. I'll answer using verified government sources.",
      timestamp: new Date()
    }]);

    // Fetch available docs for the sidebar
    fetch(`${import.meta.env.VITE_API_URL || 'http://localhost:8000'}/api/documents`)
      .then(res => res.json())
      .then(data => {
        if (isMounted.current) setAvailableDocs(data);
      })
      .catch(err => console.error("Failed to fetch docs in chat", err));
  }, []);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' });
  }, [messages]);

  const handleSendMessage = async (content: string, files?: File[]) => {
    const userMsg: Message = {
      id: Date.now().toString(),
      role: 'user',
      content,
      timestamp: new Date(),
      files: files?.map(f => ({ name: f.name, type: f.type, size: f.size }))
    };

    setMessages(prev => [...prev, userMsg]);
    setIsLoading(true);

    const assistantMsgId = (Date.now() + 1).toString();
    const assistantMsg: Message = {
      id: assistantMsgId,
      role: 'assistant',
      content: "",
      timestamp: new Date(),
    };

    setMessages(prev => [...prev, assistantMsg]);

    const result = await streamRagApi(content, (streamedText) => {
      if (isMounted.current) {
        setMessages(prev => prev.map(m =>
          m.id === assistantMsgId ? { ...m, content: streamedText } : m
        ));
      }
    });

    if (result.sources) {
      if (isMounted.current) {
        setActiveSources(result.sources);
        setMessages(prev => prev.map(m =>
          m.id === assistantMsgId ? { ...m, sources: result.sources } : m
        ));
      }
    }

    // Trigger notification if user naved away while generating
    if (window.location.hash !== '#/chat') {
      const summary = result.content.split('.').slice(0, 1).join('.') + '...';
      addNotification({
        user: "ComplianceBot",
        action: "generated",
        target: summary,
        icon: MessageSquareQuote,
      });
    }

    if (isMounted.current) setIsLoading(false);
  };

  const clearChat = () => {
    setMessages([messages[0]]);
    setActiveSources([]);
  };

  return (
    <div className="h-screen flex flex-col md:flex-row p-4 pt-4 pb-28 gap-4 overflow-hidden">
      {isVoiceMode && <VoiceAssistant onClose={() => setIsVoiceMode(false)} />}

      <div className="flex-grow flex flex-col glass rounded-3xl border border-border overflow-hidden relative shadow-2xl">
        <header className="p-4 border-b border-border flex items-center justify-between bg-surface/50">
          <div>
            <h2 className="text-lg font-bold text-primary flex items-center gap-2">
              <Sparkles className="text-emerald-500" size={18} />
              Compliance Assistant
            </h2>
            <div className="flex items-center gap-2">
              <span className="flex h-2 w-2 rounded-full bg-green-500 animate-pulse"></span>
              <p className="text-xs text-muted">Live & Grounded in verified sources</p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => setIsVoiceMode(true)}
              className="px-4 py-2 bg-emerald-600 hover:bg-emerald-500 text-white rounded-xl text-xs font-bold flex items-center gap-2 transition-all shadow-lg shadow-emerald-600/20 group"
            >
              <Mic size={14} className="group-hover:animate-pulse" />
              Realtime Voice
            </button>
            <div className="w-[1px] h-4 bg-border mx-1"></div>
            <button
              onClick={clearChat}
              className="p-2 text-muted hover:text-primary hover:bg-surface-hover rounded-lg transition-colors"
              title="Clear Chat"
            >
              <Trash2 size={18} />
            </button>
            <button className="p-2 text-muted hover:text-primary hover:bg-surface-hover rounded-lg transition-colors" title="Export Chat">
              <Download size={18} />
            </button>
          </div>
        </header>

        <div className="flex-grow overflow-y-auto p-4 space-y-6" ref={scrollRef}>
          {messages.map((msg) => (
            <div key={msg.id} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
              <div className={`max-w-[85%] rounded-2xl p-4 ${msg.role === 'user'
                ? 'bg-emerald-600 text-white rounded-tr-none shadow-lg shadow-emerald-600/10'
                : 'glass text-primary rounded-tl-none border border-border'
                }`}>
                {msg.files && msg.files.length > 0 && (
                  <div className="flex flex-wrap gap-2 mb-3">
                    {msg.files.map((f, i) => (
                      <div key={i} className="flex items-center gap-2 bg-surface-hover px-2 py-1 rounded-md text-xs border border-border">
                        <FileText size={12} />
                        <span>{f.name}</span>
                      </div>
                    ))}
                  </div>
                )}
                <div className="whitespace-pre-wrap leading-relaxed text-sm md:text-base max-w-none">
                  <span className="text-current">
                    {msg.role === 'assistant' ? (
                      <TextGenerateEffect words={msg.content || "..."} duration={0.3} filter={false} className="text-current" />
                    ) : (
                      msg.content
                    )}
                  </span>
                  {!msg.content && msg.role === 'assistant' && <span className="inline-block w-2 h-4 bg-emerald-500 animate-pulse ml-1"></span>}
                </div>
                <div className={`text-[10px] mt-2 ${msg.role === 'user' ? 'text-emerald-100' : 'text-muted'}`}>
                  {msg.timestamp.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                </div>
              </div>
            </div>
          ))}
          {isLoading && !messages[messages.length - 1].content && (
            <div className="flex justify-start">
              <div className="glass rounded-2xl p-4 rounded-tl-none border border-border flex items-center gap-3">
                <Loader2 className="animate-spin text-emerald-500" size={18} />
                <span className="text-sm text-muted">Consulting regulatory knowledge base...</span>
              </div>
            </div>
          )}
        </div>

        <div className="p-4 bg-surface/30 border-t border-border">
          <PromptInputBox onSend={handleSendMessage} />
        </div>
      </div>

      <aside className="hidden lg:flex w-80 flex-col gap-4">
        <div className="flex-grow glass rounded-3xl border border-border p-5 space-y-6 overflow-y-auto shadow-2xl">
          {/* Sources Used Section */}
          <div>
            <h3 className="text-sm font-bold text-primary uppercase tracking-wider mb-4 flex items-center gap-2">
              <Info size={16} className="text-emerald-500" />
              Sources Used
            </h3>
            <p className="text-xs text-muted mb-6">
              Verified document chunks retrieved to ground the conversation.
            </p>

            <div className="space-y-4">
              {activeSources.length > 0 ? (
                activeSources.map((source, i) => (
                  <div key={i} className="p-4 rounded-2xl bg-surface hover:bg-surface-hover border border-border hover:border-emerald-500/30 transition-colors group">
                    <div className="flex items-center justify-between mb-2">
                      <span className="px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-500 text-[10px] font-bold">
                        {source.authority}
                      </span>
                      <span className="text-[10px] text-muted">
                        Score: {(source.confidence * 100).toFixed(0)}%
                      </span>
                    </div>
                    <h4 className="text-xs font-bold text-primary mb-2 line-clamp-1">{source.title}</h4>
                    <p className="text-[11px] text-muted leading-relaxed italic mb-3 line-clamp-3">
                      "{source.preview}"
                    </p>
                    <a href={source.url} target="_blank" rel="noopener noreferrer" className="flex items-center gap-1.5 text-[10px] text-emerald-500 hover:text-emerald-400 font-medium">
                      <FileText size={12} />
                      View Original PDF
                    </a>
                  </div>
                ))
              ) : (
                <div className="flex flex-col items-center justify-center py-10 text-center space-y-4 bg-surface/30 rounded-2xl border border-white/5">
                  <div className="w-10 h-10 rounded-full bg-surface-hover flex items-center justify-center text-muted">
                    <FileText size={20} />
                  </div>
                  <p className="text-[10px] text-muted px-4">
                    Ask a question to see retrieved regulatory documents.
                  </p>
                </div>
              )}
            </div>
          </div>

          <div className="w-full h-[1px] bg-border"></div>

          {/* Available Knowledge Base Section */}
          <div>
            <h3 className="text-sm font-bold text-primary uppercase tracking-wider mb-4 flex items-center gap-2">
              <Library size={16} className="text-teal-500" />
              Knowledge Base
            </h3>
            <p className="text-xs text-muted mb-4">
              All official PDF documents currently indexed and available for RAG.
            </p>

            <div className="space-y-2 max-h-[300px] overflow-y-auto pr-2 custom-scrollbar">
              {availableDocs.map((doc, i) => (
                <a
                  key={i}
                  href={doc.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex items-center gap-3 p-3 rounded-xl bg-surface hover:bg-surface-hover border border-transparent hover:border-teal-500/30 transition-all group"
                >
                  <div className="p-2 rounded-lg bg-teal-500/10 text-teal-500 group-hover:bg-teal-500 group-hover:text-white transition-colors">
                    <FileText size={14} />
                  </div>
                  <div className="flex-1 min-w-0">
                    <p className="text-xs font-medium text-primary truncate group-hover:text-teal-400 transition-colors">{doc.title}</p>
                    <p className="text-[10px] text-muted truncate">{doc.tag} • PDF</p>
                  </div>
                </a>
              ))}
              {availableDocs.length === 0 && (
                <div className="text-center py-4 text-[10px] text-muted italic">Loading documents...</div>
              )}
            </div>
          </div>
        </div>
      </aside>
    </div>
  );
};

export default ChatPage;