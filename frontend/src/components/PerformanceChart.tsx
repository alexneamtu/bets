import { useMemo } from "react";

interface DailyData {
  date: string;
  pnl: number;
}

interface PerformanceChartProps {
  data: DailyData[];
  title?: string;
}

/**
 * Simple CSS-based bar chart for displaying daily P/L performance.
 * No external dependencies required.
 */
function PerformanceChart({ data, title = "Daily P/L" }: PerformanceChartProps) {
  const chartData = useMemo(() => {
    if (data.length === 0) return { bars: [], maxAbsValue: 0, cumulativeData: [] };

    // Calculate max absolute value for scaling
    const maxAbsValue = Math.max(...data.map((d) => Math.abs(d.pnl)), 1);

    // Calculate cumulative P/L
    let cumulative = 0;
    const cumulativeData = data.map((d) => {
      cumulative += d.pnl;
      return { date: d.date, cumulative };
    });

    // Prepare bar data with percentage heights
    const bars = data.map((d) => ({
      date: d.date,
      pnl: d.pnl,
      heightPercent: Math.abs(d.pnl) / maxAbsValue * 100,
      isPositive: d.pnl >= 0,
    }));

    return { bars, maxAbsValue, cumulativeData };
  }, [data]);

  if (data.length === 0) {
    return (
      <div className="card">
        <div className="card-body text-center text-muted">
          No data available for chart
        </div>
      </div>
    );
  }

  // Format date to short format (e.g., "Jan 15")
  const formatDate = (dateStr: string) => {
    const date = new Date(dateStr);
    return date.toLocaleDateString("en-US", { month: "short", day: "numeric" });
  };

  // Calculate summary stats
  const totalPnl = data.reduce((sum, d) => sum + d.pnl, 0);
  const profitableDays = data.filter((d) => d.pnl > 0).length;
  const losingDays = data.filter((d) => d.pnl < 0).length;
  const bestDay = Math.max(...data.map((d) => d.pnl));
  const worstDay = Math.min(...data.map((d) => d.pnl));

  return (
    <div className="card">
      <div className="card-header bg-dark text-white d-flex justify-content-between align-items-center">
        <strong>{title}</strong>
        <span className={totalPnl >= 0 ? "text-success" : "text-danger"}>
          {totalPnl >= 0 ? "+" : ""}{totalPnl.toFixed(2)} RON
        </span>
      </div>
      <div className="card-body">
        {/* Bar Chart */}
        <div
          className="d-flex align-items-end justify-content-between"
          style={{ height: "200px", gap: "2px" }}
        >
          {chartData.bars.map((bar, index) => (
            <div
              key={bar.date}
              className="d-flex flex-column align-items-center"
              style={{ flex: 1, maxWidth: "40px" }}
            >
              {/* Bar */}
              <div
                className={`rounded-top ${bar.isPositive ? "bg-success" : "bg-danger"}`}
                style={{
                  width: "100%",
                  height: `${Math.max(bar.heightPercent, 5)}%`,
                  minHeight: "4px",
                  opacity: 0.8,
                  transition: "height 0.3s ease",
                }}
                title={`${formatDate(bar.date)}: ${bar.pnl >= 0 ? "+" : ""}${bar.pnl.toFixed(2)} RON`}
              />
              {/* Date label (only show every few bars if many) */}
              {(data.length <= 7 || index % Math.ceil(data.length / 7) === 0) && (
                <small
                  className="text-muted mt-1"
                  style={{ fontSize: "0.65rem", whiteSpace: "nowrap" }}
                >
                  {formatDate(bar.date).split(" ")[1]}
                </small>
              )}
            </div>
          ))}
        </div>

        {/* Zero line */}
        <div
          className="border-top border-secondary"
          style={{ marginTop: "-1px" }}
        />

        {/* Legend/Stats */}
        <div className="row mt-3 text-center g-2">
          <div className="col-3">
            <small className="text-muted d-block">Profitable</small>
            <span className="text-success fw-bold">{profitableDays}</span>
          </div>
          <div className="col-3">
            <small className="text-muted d-block">Losing</small>
            <span className="text-danger fw-bold">{losingDays}</span>
          </div>
          <div className="col-3">
            <small className="text-muted d-block">Best Day</small>
            <span className="text-success fw-bold">+{bestDay.toFixed(0)}</span>
          </div>
          <div className="col-3">
            <small className="text-muted d-block">Worst Day</small>
            <span className="text-danger fw-bold">{worstDay.toFixed(0)}</span>
          </div>
        </div>
      </div>
    </div>
  );
}

export default PerformanceChart;
