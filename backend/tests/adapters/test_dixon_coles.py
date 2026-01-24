"""Tests for Dixon-Coles tau correction implementation."""

import pytest

from app.adapters.penaltyblog_adapter import dixon_coles_tau_correction


class TestDixonColesTauCorrection:
    """Test the tau correction factor for low-scoring games."""

    def test_tau_correction_0_0(self):
        """Both teams score 0 - should reduce probability (negative rho)."""
        correction = dixon_coles_tau_correction(0, 0, 1.0, 1.0, rho=-0.13)
        # tau = 1 - lambda_home * lambda_away * rho
        # tau = 1 - 1.0 * 1.0 * (-0.13) = 1.13
        assert correction > 1.0

    def test_tau_correction_0_1(self):
        """Home 0, Away 1 - away defense stronger than expected."""
        correction = dixon_coles_tau_correction(0, 1, 1.0, 1.0, rho=-0.13)
        # tau = 1 + lambda_home * rho
        # tau = 1 + 1.0 * (-0.13) = 0.87
        assert correction < 1.0

    def test_tau_correction_1_0(self):
        """Home 1, Away 0 - home attack stronger than expected."""
        correction = dixon_coles_tau_correction(1, 0, 1.0, 1.0, rho=-0.13)
        # tau = 1 + lambda_away * rho
        # tau = 1 + 1.0 * (-0.13) = 0.87
        assert correction < 1.0

    def test_tau_correction_1_1(self):
        """Both score 1 - slight adjustment."""
        correction = dixon_coles_tau_correction(1, 1, 1.0, 1.0, rho=-0.13)
        # tau = 1 - rho = 1 - (-0.13) = 1.13
        assert correction > 1.0

    def test_tau_correction_high_scoring(self):
        """High scoring game (3-2) - no correction needed."""
        correction = dixon_coles_tau_correction(3, 2, 1.5, 1.2, rho=-0.13)
        assert correction == 1.0

    def test_tau_correction_2_0(self):
        """2-0 game - no correction (only 0-0, 0-1, 1-0, 1-1 get corrected)."""
        correction = dixon_coles_tau_correction(2, 0, 1.5, 1.0, rho=-0.13)
        assert correction == 1.0

    def test_tau_correction_different_expected_goals(self):
        """Test with different expected goals values."""
        # 0-0 with high expected goals (strong teams)
        correction = dixon_coles_tau_correction(0, 0, 2.0, 1.5, rho=-0.13)
        # tau = 1 - 2.0 * 1.5 * (-0.13) = 1 + 0.39 = 1.39
        assert 1.35 < correction < 1.45

    def test_tau_correction_positive_rho(self):
        """Test with positive rho (unusual but should work)."""
        correction = dixon_coles_tau_correction(0, 0, 1.0, 1.0, rho=0.1)
        # tau = 1 - 1.0 * 1.0 * 0.1 = 0.9
        assert 0.85 < correction < 0.95
