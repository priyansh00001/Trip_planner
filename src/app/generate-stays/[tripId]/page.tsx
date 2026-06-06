"use client"

import { useEffect, useState } from "react"
import { useParams, useRouter } from "next/navigation"
import { motion, AnimatePresence } from "framer-motion"
import { Loader2, AlertCircle } from "lucide-react"

import { createClient } from "@/lib/supabase/client"

const loadingSteps = [
  "Searching for the best stays",
  "Comparing hostels & hotels",
  "Checking ratings & reviews",
  "Finding stays near top attractions",
  "Preparing your options",
]

export default function GenerateStaysPage() {
  const router = useRouter()
  const params = useParams()
  const [currentStep, setCurrentStep] = useState(0)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const interval = setInterval(() => {
      setCurrentStep((prev) => (prev < loadingSteps.length - 1 ? prev + 1 : prev))
    }, 2500)
    return () => clearInterval(interval)
  }, [])

  useEffect(() => {
    async function generateStays() {
      if (!params || !params.tripId) return

      try {
        let tripData: any = null

        if (params.tripId === "anonymous") {
          const stored = localStorage.getItem("anonymous_trip")
          if (!stored) { router.push("/trip-input"); return }
          tripData = JSON.parse(stored)
        } else {
          const supabase = createClient()
          const { data, error: tripError } = await supabase
            .from('trips').select('*').eq('id', params.tripId).single()
          if (tripError || !data) throw new Error("Could not find trip details.")
          tripData = data
        }

        const res = await fetch("/api/generate-stays", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(tripData),
        })

        const data = await res.json()
        if (!res.ok) throw new Error(data.error || "Failed to generate stay options")

        if (params.tripId === "anonymous") {
          localStorage.setItem("anonymous_trip", JSON.stringify({
            ...tripData,
            plan_data: { stays: data.stays, destination: tripData.destination },
            status: 'selecting_stay'
          }))
          router.push(`/select-stay/anonymous`)
        } else {
          const supabase = createClient()
          const { error: updateError } = await supabase
            .from('trips')
            .update({
              plan_data: { stays: data.stays, destination: tripData.destination },
              status: 'selecting_stay'
            })
            .eq('id', params.tripId)
          if (updateError) throw new Error("Failed to save stays to database.")
          router.push(`/select-stay/${params.tripId}`)
        }
      } catch (err: any) {
        console.error(err)
        setError(err.message)
      }
    }
    generateStays()
  }, [params, router])

  if (error) {
    return (
      <div className="min-h-screen flex flex-col justify-center items-center py-12 px-6 relative w-full">
        {/* Atmospheric background watermark */}
        <div className="fixed inset-0 -z-10">
          <div className="absolute inset-0 bg-[url('https://images.unsplash.com/photo-1469854523086-cc02fe5d8800?q=80&w=2000&auto=format&fit=crop')] bg-cover bg-center opacity-[0.08] dark:opacity-[0.14]" />
          <div className="absolute inset-0 bg-gradient-to-b from-background/40 via-transparent to-background" />
        </div>

        {/* Main Glassmorphic Card */}
        <div className="w-full max-w-md bg-card/75 backdrop-blur-2xl border border-border/40 rounded-[32px] p-8 md:p-12 shadow-2xl shadow-black/10 text-center font-sans">
          <div className="flex items-center justify-center gap-2 mb-6">
            <AlertCircle className="h-10 w-10 text-destructive" />
          </div>
          <h2 className="font-serif text-3xl tracking-tight mb-4">Something went wrong</h2>
          <p className="text-xs text-muted-foreground/80 leading-relaxed mb-8">{error}</p>
          <div className="flex flex-col gap-3">
            <button
              onClick={() => window.location.reload()}
              className="w-full flex items-center justify-center gap-2 rounded-full py-4 text-xs font-bold uppercase tracking-[0.2em] bg-[var(--gold)] text-background hover:bg-[var(--gold)]/90 shadow-lg shadow-[var(--gold)]/10 hover:shadow-[var(--gold)]/20 transition-all cursor-pointer font-sans"
            >
              Retry
            </button>
            <button
              onClick={() => router.push('/dashboard')}
              className="w-full flex items-center justify-center gap-2 rounded-full py-4 text-xs font-bold uppercase tracking-[0.2em] border border-border/60 hover:bg-muted/50 transition-colors cursor-pointer text-foreground font-sans"
            >
              Back to Dashboard
            </button>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="flex min-h-screen flex-col items-center justify-center p-6 overflow-hidden relative">
      {/* Ambient glow */}
      <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-72 h-72 bg-[var(--gold)]/5 rounded-full blur-3xl" />

      <div className="z-10 flex flex-col items-center text-center max-w-md">
        {/* Spinner */}
        <Loader2 className="h-10 w-10 animate-spin text-[var(--gold)] mb-10" />

        {/* Step text */}
        <AnimatePresence mode="wait">
          <motion.p
            key={currentStep}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -10 }}
            transition={{ duration: 0.4 }}
            className="font-serif text-2xl md:text-3xl tracking-tight text-foreground"
          >
            {loadingSteps[currentStep]}
          </motion.p>
        </AnimatePresence>

        <p className="text-[10px] uppercase tracking-[0.2em] text-muted-foreground mt-6">
          Finding the perfect basecamp
        </p>

        {/* Progress dots */}
        <div className="flex gap-2 mt-8">
          {loadingSteps.map((_, i) => (
            <div
              key={i}
              className={`h-1 w-8 transition-all duration-500 ${
                i <= currentStep ? 'bg-[var(--gold)]' : 'bg-border/30'
              }`}
            />
          ))}
        </div>
      </div>
    </div>
  )
}
