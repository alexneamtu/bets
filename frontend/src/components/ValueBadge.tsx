interface ValueBadgeProps {
  ev: number;
  edgePercentage: number;
}

function ValueBadge({ ev, edgePercentage }: ValueBadgeProps) {
  if (ev <= 0 || edgePercentage < 5) {
    return null;
  }

  const getBadgeClass = () => {
    if (edgePercentage >= 10) return "bg-success";
    if (edgePercentage >= 7) return "bg-info";
    return "bg-warning text-dark";
  };

  const getBadgeLabel = () => {
    if (edgePercentage >= 10) return "High value bet";
    if (edgePercentage >= 7) return "Good value bet";
    return "Moderate value bet";
  };

  return (
    <span
      className={`badge ${getBadgeClass()} ms-2`}
      aria-label={`${getBadgeLabel()}: ${edgePercentage.toFixed(1)}% expected value`}
    >
      +{edgePercentage.toFixed(1)}% EV
    </span>
  );
}

export default ValueBadge;
