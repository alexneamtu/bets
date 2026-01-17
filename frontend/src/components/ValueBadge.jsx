import PropTypes from 'prop-types';

function ValueBadge({ ev, edgePercentage }) {
  if (ev <= 0 || edgePercentage < 5) {
    return null;
  }

  const getBadgeClass = () => {
    if (edgePercentage >= 10) return 'bg-success';
    if (edgePercentage >= 7) return 'bg-info';
    return 'bg-warning text-dark';
  };

  return (
    <span className={`badge ${getBadgeClass()} ms-2`}>
      +{edgePercentage.toFixed(1)}% EV
    </span>
  );
}

ValueBadge.propTypes = {
  ev: PropTypes.number.isRequired,
  edgePercentage: PropTypes.number.isRequired,
};

export default ValueBadge;
