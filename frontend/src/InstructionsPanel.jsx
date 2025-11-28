/**
 * InstructionsPanel
 * ------------------
 * This component displays a simple instructional guide for users.
 * It appears inside the "Instructions" tab of the UI and explains
 * the end-to-end workflow:
 *  - starting the backend
 *  - uploading BPMN + JSON files
 *  - choosing sensitivity analysis settings
 *  - running simulations
 *  - viewing results
 *
 * Pure presentational component: no state, no side effects.
 */

export default function InstructionsPanel() {
  return (
    <div className="bg-white/90 rounded-2xl border border-gray-100 p-6">
      
      {/* Section Header */}
      <h3 className="font-semibold text-gray-900 mb-2">Instructions</h3>

      {/* Ordered list of steps guiding the entire workflow */}
      <ol className="list-decimal list-inside space-y-1 text-sm text-gray-600">
        <li>Start the backend (e.g., <code>python app.py</code>).</li>
        <li>Upload BPMN (.bpmn/.xml) and JSON configuration files.</li>
        <li>
          Select <em>Sensitivity Analysis</em> method and <em>Analysis Scope</em>.
        </li>
        <li>Configure sensitivity analysis parameters (and seed).</li>
        <li>Pick the dimensions (tiles) according to the scope rule.</li>
        <li>Click “Run Simulation”.</li>
        <li>See the result above.</li>
      </ol>
      
    </div>
  );
}
