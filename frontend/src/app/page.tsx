"use client"

import { useState, useRef, useEffect } from "react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
// import { ScrollArea } from "@/components/ui/scroll-area"
import { Send, Bot, User, Loader2, Settings, FileText } from "lucide-react"
import axios from "axios"
import ReactMarkdown from "react-markdown"
import remarkGfm from "remark-gfm"
import { ModeToggle } from "@/components/mode-toggle"
import Link from "next/link"

interface Message {
  role: "user" | "bot"
  content: string
  sources?: string[]
}

export default function Home() {
  const [messages, setMessages] = useState<Message[]>([
    { role: "bot", content: "Merhaba! Ben **AI Asistanı**. Size nasıl yardımcı olabilirim?" }
  ])
  const [input, setInput] = useState("")
  const [isLoading, setIsLoading] = useState(false)
  const scrollRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  // Load chat history from local storage on mount
  useEffect(() => {
    const saved = localStorage.getItem("chat_history")
    if (saved) {
      try {
        setMessages(JSON.parse(saved))
      } catch (e) {
        console.error("Failed to parse chat history", e)
      }
    }
  }, [])

  // Save chat history to local storage whenever messages change
  useEffect(() => {
    if (messages.length > 0) {
      localStorage.setItem("chat_history", JSON.stringify(messages))
    }
  }, [messages])

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollIntoView({ behavior: "smooth" })
    }
  }, [messages, isLoading])

  const handleSend = async (text: string = input) => {
    if (!text.trim()) return

    const userMessage: Message = { role: "user", content: text }
    setMessages(prev => [...prev, userMessage])
    setInput("")
    setIsLoading(true)

    try {
      // Dinamik URL: Tarayıcı hangi adresteyse (localhost veya 192.168.x.x), API'ye de o adresten git.
      const apiBaseUrl = typeof window !== 'undefined' 
        ? `${window.location.protocol}//${window.location.hostname}:8001`
        : "http://localhost:8001";

      // Son 6 mesajı geçmiş olarak gönder (Context window'u çok şişirmemek için)
      const history = messages.slice(-6).map(m => ({
        role: m.role,
        content: m.content
      }));

      const response = await axios.post(`${apiBaseUrl}/query`, {
        question: userMessage.content,
        history: history
      })

      const botMessage: Message = {
        role: "bot",
        content: response.data.answer,
        sources: response.data.sources
      }
      setMessages(prev => [...prev, botMessage])
    } catch (error) {
      console.error("Error sending message:", error)
      setMessages(prev => [...prev, { role: "bot", content: "Üzgünüm, bir hata oluştu. Lütfen tekrar deneyin." }])
    } finally {
      setIsLoading(false)
      // Focus back on input after sending
      setTimeout(() => inputRef.current?.focus(), 100)
    }
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }

  return (
    <div className="flex h-screen w-full flex-col bg-gradient-to-b from-primary/10 to-background dark:from-primary/15 dark:to-background transition-colors duration-300">
      {/* Header */}
      <header className="flex items-center justify-between border-b bg-background/80 px-6 py-4 backdrop-blur-md sticky top-0 z-50 shadow-sm">
        <div className="flex items-center gap-3">
          <div>
            <h1 className="font-bold text-xl tracking-tight">RAG Chatbot</h1>
            <p className="text-xs text-muted-foreground font-medium">Yapay Zeka Destekli Sohbet</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <ModeToggle />
          <Link href="/documents">
            <Button variant="ghost" size="sm" className="gap-2 text-muted-foreground hover:text-primary">
              <Settings className="h-4 w-4" />
              <span className="hidden sm:inline">Döküman Yükle</span>
            </Button>
          </Link>
        </div>
      </header>

      {/* Main Chat Area */}
      <main className="flex-1 overflow-hidden relative flex flex-col">
        <div className="flex-1 overflow-y-auto px-4">
          <div className="mx-auto max-w-3xl py-8 flex flex-col gap-6 min-h-full">
            
            {/* Welcome Section (Only show if just 1 message) */}
            {messages.length === 1 && (
              <div className="flex-1 flex flex-col items-center justify-center text-center space-y-8 my-10 animate-in fade-in slide-in-from-bottom-4 duration-700">
                <div className="space-y-2">
                  <h2 className="text-3xl font-bold tracking-tighter sm:text-4xl md:text-5xl bg-clip-text text-transparent bg-gradient-to-r from-primary to-primary/60 pb-2">
                    Size nasıl yardımcı olabilirim?
                  </h2>
                  <p className="text-muted-foreground max-w-[600px] mx-auto text-lg">
                    Merak ettiklerinizi sorabilirsiniz.
                  </p>
                </div>
              </div>
            )}

            {/* Messages */}
            {messages.map((msg, index) => (
              <div
                key={index}
                className={`flex items-start gap-4 animate-in fade-in slide-in-from-bottom-2 duration-300 ${
                  msg.role === "user" ? "flex-row-reverse" : "flex-row"
                }`}
              >
                <div
                  className={`w-10 h-10 rounded-full flex items-center justify-center shrink-0 shadow-sm border ${
                    msg.role === "user" 
                      ? "bg-primary text-primary-foreground border-primary" 
                      : "bg-card text-primary border-border"
                  }`}
                >
                  {msg.role === "user" ? <User className="w-5 h-5" /> : <Bot className="w-5 h-5" />}
                </div>
                
                <div className={`flex flex-col gap-2 max-w-[85%] ${msg.role === "user" ? "items-end" : "items-start"}`}>
                  <div
                    className={`px-5 py-3.5 rounded-2xl shadow-sm ${
                      msg.role === "user"
                        ? "bg-primary text-primary-foreground rounded-tr-sm"
                        : "bg-card border text-card-foreground rounded-tl-sm"
                    }`}
                  >
                    <div className={`prose prose-sm max-w-none break-words ${
                        msg.role === "user" 
                          ? "prose-headings:text-primary-foreground prose-p:text-primary-foreground prose-strong:text-primary-foreground prose-a:text-primary-foreground prose-ul:text-primary-foreground prose-ol:text-primary-foreground prose-li:text-primary-foreground" 
                          : "dark:prose-invert"
                      }`}>
                      <ReactMarkdown 
                        remarkPlugins={[remarkGfm]}
                        components={{
                          a: ({node, ...props}) => <a {...props} className="text-blue-500 hover:underline" target="_blank" rel="noopener noreferrer" />,
                          ul: ({node, ...props}) => <ul {...props} className="list-disc pl-4 my-2" />,
                          ol: ({node, ...props}) => <ol {...props} className="list-decimal pl-4 my-2" />,
                        }}
                      >
                        {msg.content}
                      </ReactMarkdown>
                    </div>
                  </div>

                  {/* Sources Section */}
                  {msg.sources && msg.sources.length > 0 && (
                    <div className="flex flex-wrap gap-2 mt-1 ml-1">
                      {msg.sources.map((source, idx) => (
                        <div 
                          key={idx} 
                          className="flex items-center gap-1.5 text-xs bg-muted/50 px-2.5 py-1 rounded-full border text-muted-foreground hover:bg-muted transition-colors cursor-help"
                          title={source}
                        >
                          <FileText className="w-3 h-3" />
                          <span className="max-w-[200px] truncate">{source.split(/[/\\]/).pop()}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))}

            {/* Loading Indicator */}
            {isLoading && (
              <div className="flex items-start gap-4 animate-in fade-in duration-300">
                <div className="w-10 h-10 rounded-full bg-card border flex items-center justify-center shrink-0 shadow-sm">
                  <Bot className="w-5 h-5 text-primary" />
                </div>
                <div className="bg-card border px-5 py-4 rounded-2xl rounded-tl-sm shadow-sm flex items-center gap-2">
                  <span className="w-2 h-2 bg-primary/50 rounded-full animate-bounce [animation-delay:-0.3s]"></span>
                  <span className="w-2 h-2 bg-primary/50 rounded-full animate-bounce [animation-delay:-0.15s]"></span>
                  <span className="w-2 h-2 bg-primary/50 rounded-full animate-bounce"></span>
                </div>
              </div>
            )}
            
            {/* Spacer for bottom input */}
            <div className="h-4" ref={scrollRef} />
          </div>
        </div>

        {/* Input Area */}
        <div className="p-4 bg-background/80 backdrop-blur-md border-t">
          <div className="mx-auto max-w-3xl relative">
            <div className="relative flex items-center">
              <Input
                ref={inputRef}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder="Bir soru sorun..."
                className="pr-12 py-6 pl-6 rounded-full border-muted-foreground/20 shadow-sm focus-visible:ring-primary/20 text-base"
                disabled={isLoading}
              />
              <Button 
                onClick={() => handleSend()} 
                disabled={isLoading || !input.trim()}
                size="icon"
                className="absolute right-2 rounded-full w-10 h-10 shadow-sm transition-all hover:scale-105 active:scale-95"
              >
                {isLoading ? (
                  <Loader2 className="w-5 h-5 animate-spin" />
                ) : (
                  <Send className="w-5 h-5 ml-0.5" />
                )}
              </Button>
            </div>
            <p className="text-center text-[10px] text-muted-foreground mt-2">
              Yapay zeka hata yapabilir. Önemli bilgileri kontrol edin.
            </p>
          </div>
        </div>
      </main>
    </div>
  )
}
