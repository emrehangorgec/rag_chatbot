"use client"

import { useState, useEffect } from "react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card"
import { Upload, FileText, CheckCircle, AlertCircle, Loader2, RefreshCw, Database } from "lucide-react"
import axios from "axios"
import Link from "next/link"
import { ScrollArea } from "@/components/ui/scroll-area"

export default function DocumentsPage() {
  const [file, setFile] = useState<File | null>(null)
  const [isUploading, setIsUploading] = useState(false)
  const [status, setStatus] = useState<{ type: "success" | "error" | null, message: string }>({ type: null, message: "" })
  const [documents, setDocuments] = useState<string[]>([])
  const [docCount, setDocCount] = useState(0)
  const [isLoadingDocs, setIsLoadingDocs] = useState(true)

  const apiBaseUrl = typeof window !== 'undefined'
    ? `${window.location.protocol}//${window.location.hostname}:8001`
    : "http://localhost:8001";

  const fetchDocuments = async () => {
    setIsLoadingDocs(true)
    try {
      const response = await axios.get(`${apiBaseUrl}/documents`)
      setDocuments(response.data.documents)
      setDocCount(response.data.count)
    } catch (error) {
      console.error("Failed to fetch documents:", error)
    } finally {
      setIsLoadingDocs(false)
    }
  }

  useEffect(() => {
    fetchDocuments()
  }, [])

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      const selectedFile = e.target.files[0]
      if (selectedFile.type !== "application/pdf") {
        setStatus({ type: "error", message: "Lütfen sadece PDF dosyası yükleyin." })
        setFile(null)
        return
      }
      setFile(selectedFile)
      setStatus({ type: null, message: "" })
    }
  }

  const handleUpload = async () => {
    if (!file) return

    setIsUploading(true)
    setStatus({ type: null, message: "" })

    const formData = new FormData()
    formData.append("file", file)

    try {
      await axios.post(`${apiBaseUrl}/documents/upload`, formData, {
        headers: {
          "Content-Type": "multipart/form-data",
        },
      })

      setStatus({ type: "success", message: "Dosya başarıyla yüklendi ve işleme alındı." })
      setFile(null)
      // Refresh document list after a short delay to allow ingestion to start/finish
      setTimeout(fetchDocuments, 2000)
    } catch (error: any) {
      console.error("Upload error:", error)
      const errorMessage = error.response?.data?.detail || "Yükleme sırasında bir hata oluştu."
      setStatus({ type: "error", message: errorMessage })
    } finally {
      setIsUploading(false)
    }
  }

  return (
    <div className="min-h-screen bg-gradient-to-b from-primary/10 to-background dark:from-primary/15 dark:to-background transition-colors duration-300 p-4 md:p-8">
      <div className="max-w-6xl mx-auto space-y-6">
        <div className="flex items-center justify-between">
          <h1 className="text-3xl font-bold flex items-center gap-2">
            <Database className="h-8 w-8" />
            Dokümanlar
          </h1>
          <Link href="/">
            <Button variant="outline">Sohbete Dön</Button>
          </Link>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          {/* Sol Kolon: Doküman Listesi */}
          <Card className="md:col-span-1 h-[calc(100vh-200px)] flex flex-col">
            <CardHeader className="pb-3">
              <div className="flex items-center justify-between">
                <CardTitle className="text-lg">Mevcut Dokümanlar</CardTitle>
                <Button variant="ghost" size="icon" onClick={fetchDocuments} disabled={isLoadingDocs}>
                  <RefreshCw className={`h-4 w-4 ${isLoadingDocs ? "animate-spin" : ""}`} />
                </Button>
              </div>
              <CardDescription>
                Veritabanında {docCount} adet doküman indekslenmiş durumda.
              </CardDescription>
            </CardHeader>
            <CardContent className="flex-1 overflow-hidden p-0">
              <ScrollArea className="h-full px-4 pb-4">
                {isLoadingDocs ? (
                  <div className="flex justify-center py-8">
                    <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
                  </div>
                ) : documents.length > 0 ? (
                  <ul className="space-y-2">
                    {documents.map((doc, index) => (
                      <li key={index} className="flex items-start gap-2 text-sm p-2 rounded hover:bg-muted/50 transition-colors border border-transparent hover:border-border">
                        <FileText className="h-4 w-4 mt-0.5 text-primary shrink-0" />
                        <span className="break-all">{doc}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <div className="text-center py-8 text-muted-foreground text-sm">
                    Henüz hiç doküman yüklenmemiş.
                  </div>
                )}
              </ScrollArea>
            </CardContent>
          </Card>

          {/* Sağ Kolon: Yükleme Formu */}
          <div className="md:col-span-2">
            <Card>
              <CardHeader>
                <CardTitle>Yeni Doküman Yükle</CardTitle>
                <CardDescription>
                  Sisteme yeni bir PDF dokümanı ekleyin. Eğer doküman daha önce eklendiyse güncellenecektir.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-6">
                <div className="border-2 border-dashed rounded-lg p-8 text-center hover:bg-muted/50 transition-colors cursor-pointer relative">
                  <Input
                    type="file"
                    accept=".pdf"
                    onChange={handleFileChange}
                    disabled={isUploading}
                    className="absolute inset-0 w-full h-full opacity-0 cursor-pointer"
                  />
                  <div className="flex flex-col items-center gap-2 pointer-events-none">
                    <Upload className="h-10 w-10 text-muted-foreground" />
                    <p className="text-sm font-medium">
                      {file ? file.name : "Dosya seçmek için tıklayın veya sürükleyin"}
                    </p>
                    <p className="text-xs text-muted-foreground">Sadece PDF dosyaları (Maks. 50MB)</p>
                  </div>
                </div>

                {file && (
                  <div className="flex items-center justify-between bg-muted p-3 rounded-md">
                    <div className="flex items-center gap-2 text-sm">
                      <FileText className="h-4 w-4 text-primary" />
                      <span className="font-medium truncate max-w-[200px]">{file.name}</span>
                      <span className="text-muted-foreground text-xs">({(file.size / 1024 / 1024).toFixed(2)} MB)</span>
                    </div>
                    <Button onClick={handleUpload} disabled={isUploading}>
                      {isUploading ? (
                        <>
                          <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                          Yükleniyor...
                        </>
                      ) : (
                        "Yüklemeyi Başlat"
                      )}
                    </Button>
                  </div>
                )}

                {status.message && (
                  <div className={`flex items-center gap-2 text-sm p-4 rounded-md border ${
                    status.type === "success"
                      ? "bg-green-50 text-green-900 border-green-200 dark:bg-green-900/20 dark:text-green-300 dark:border-green-900"
                      : "bg-red-50 text-red-900 border-red-200 dark:bg-red-900/20 dark:text-red-300 dark:border-red-900"
                  }`}>
                    {status.type === "success" ? <CheckCircle className="h-5 w-5 shrink-0" /> : <AlertCircle className="h-5 w-5 shrink-0" />}
                    <span>{status.message}</span>
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
        </div>
      </div>
    </div>
  )
}
