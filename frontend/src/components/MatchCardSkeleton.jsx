import React from 'react';

function MatchCardSkeleton() {
  return (
    <div className="card mb-3 shadow-sm">
      <div className="card-body">
        <div className="row align-items-center">
          <div className="col-md-5">
            <div className="placeholder-glow">
              <span className="placeholder col-8"></span>
              <span className="placeholder col-6"></span>
            </div>
          </div>
          <div className="col-md-4">
            <div className="placeholder-glow d-flex justify-content-around">
              <span className="placeholder col-2"></span>
              <span className="placeholder col-2"></span>
              <span className="placeholder col-2"></span>
            </div>
          </div>
          <div className="col-md-3 text-end">
            <button className="btn btn-secondary btn-sm disabled placeholder col-6">
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

export default MatchCardSkeleton;
