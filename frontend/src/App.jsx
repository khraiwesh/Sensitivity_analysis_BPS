import { useState } from "react";
import SamplingAndSimulation from "./SamplingAndSimulation";
import InstructionsPanel from "./InstructionsPanel";
import SensitivityAnalysis from "./SensitivityAnalysis";

export default function App() {
  const [activeTab, setActiveTab] = useState("sampling"); // "instructions" | "sampling" | "sensitivity"

  return (
    <div className="min-h-screen grid place-items-center bg-gradient-to-br from-indigo-50 to-blue-100">
      <div className="w-full max-w-2xl px-4">
        <div className="bg-white/90 backdrop-blur rounded-2xl shadow-xl p-8">
          {/* Header */}
          <h1 className="text-3xl font-bold text-gray-900">BPMN Simulation</h1>
          <p className="text-gray-600 mt-1 mb-6">
            Upload your BPMN and JSON files, choose sensitivity options, and run
            a simulation.
          </p>

          {/* Tabs */}
          <div className="border-b border-gray-200 mb-6">
            <nav className="-mb-px flex space-x-4 text-sm font-medium">
              <button
                type="button"
                onClick={() => setActiveTab("instructions")}
                className={[
                  "pb-2 border-b-2 px-1",
                  activeTab === "instructions"
                    ? "border-indigo-500 text-indigo-700"
                    : "border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300",
                ].join(" ")}
              >
                Instructions
              </button>
              <button
                type="button"
                onClick={() => setActiveTab("sampling")}
                className={[
                  "pb-2 border-b-2 px-1",
                  activeTab === "sampling"
                    ? "border-indigo-500 text-indigo-700"
                    : "border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300",
                ].join(" ")}
              >
                Sampling &amp; Simulation
              </button>
              <button
                type="button"
                onClick={() => setActiveTab("sensitivity")}
                className={[
                  "pb-2 border-b-2 px-1",
                  activeTab === "sensitivity"
                    ? "border-indigo-500 text-indigo-700"
                    : "border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300",
                ].join(" ")}
              >
                Sensitivity Analysis
              </button>
            </nav>
          </div>

          {/* Tab content */}
          <div>
            {activeTab === "instructions" && <InstructionsPanel />}
            {activeTab === "sampling" && <SamplingAndSimulation />}
            {activeTab === "sensitivity" && <SensitivityAnalysis />}
          </div>
        </div>
      </div>
    </div>
  );
}
