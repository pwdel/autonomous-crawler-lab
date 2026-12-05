import unittest

from experiments.mechanical_r2_geometry import (
    bounds_min_max,
    contains,
    overlap_mm3,
    route_budget,
    screw_stack,
)


class BoundsTests(unittest.TestCase):
    def test_applies_manufacturing_expansion_on_each_face(self):
        self.assertEqual(
            bounds_min_max((-4, 1, 2), (8, 4, 2), tolerance_mm=0.5),
            ((-4.5, 0.5, 1.5), (4.5, 5.5, 4.5)),
        )
        first = bounds_min_max((0, 0, 0), (10, 10, 10), tolerance_mm=0.5)
        second = bounds_min_max((10.25, 0, 0), (10, 10, 10))
        self.assertEqual(overlap_mm3(first, second), 25)

    def test_rounds_expanded_faces_outward_to_preserve_interference(self):
        right = ((100, 0, 0), (200, 10, 10))
        expanded = bounds_min_max((1e-15, 0, 0), (99.5, 10, 10), tolerance_mm=0.5)
        self.assertGreater(overlap_mm3(expanded, right), 0)

        left = ((-200, 0, 0), (-100, 10, 10))
        expanded = bounds_min_max(
            (-99.5, 0, 0), (10, 10, 10), tolerance_mm=0.500000000000001
        )
        self.assertGreater(overlap_mm3(expanded, left), 0)

        exact = bounds_min_max((0, 0, 0), (99.5, 10, 10), tolerance_mm=0.5)
        self.assertEqual(overlap_mm3(exact, right), 0)

    def test_rejects_invalid_origins_sizes_and_tolerances(self):
        for origin, size, tolerance in (
            ((0, 0), (1, 1, 1), 0),
            ((0, 0, float("nan")), (1, 1, 1), 0),
            ((0, 0, 0), (1, 0, 1), 0),
            ((0, 0, 0), (1, -1, 1), 0),
            ((0, 0, 0), (1, float("inf"), 1), 0),
            ((0, 0, 0), ("1", 1, 1), 0),
            ((0, 0, 0), (True, 1, 1), 0),
            ((0, 0, 0), (1, 1, 1), -0.1),
            ((0, 0, 0), (1, 1, 1), float("inf")),
            ((1e308, 0, 0), (1e308, 1, 1), 0),
            ((1e16, 0, 0), (1, 1, 1), 0),
            ((10 ** 400, 0, 0), (1, 1, 1), 0),
        ):
            with self.subTest(origin=origin, size=size, tolerance=tolerance):
                with self.assertRaises(ValueError):
                    bounds_min_max(origin, size, tolerance)


class FitTests(unittest.TestCase):
    outer = ([0, 0, 0], [10, 10, 10])

    def test_touching_faces_edges_and_corners_have_zero_overlap(self):
        for other in (
            ([10, 0, 0], [20, 10, 10]),
            ([10, 10, 0], [20, 20, 10]),
            ([10, 10, 10], [20, 20, 20]),
        ):
            with self.subTest(other=other):
                self.assertEqual(overlap_mm3(self.outer, other), 0)

    def test_positive_intersection_reports_symmetric_cubic_mm(self):
        other = ([9, 0, 0], [20, 10, 10])
        self.assertEqual(overlap_mm3(self.outer, other), 100)
        self.assertEqual(overlap_mm3(other, self.outer), 100)

    def test_separate_boxes_do_not_overlap(self):
        self.assertEqual(overlap_mm3(self.outer, ([11, 0, 0], [20, 10, 10])), 0)

    def test_containment_is_asymmetric_and_checks_both_walls(self):
        inner = ([1, 2, 3], [9, 8, 7])
        self.assertTrue(contains(self.outer, inner))
        self.assertFalse(contains(inner, self.outer))
        self.assertFalse(contains(self.outer, ([-1, 2, 3], [9, 8, 7])))
        self.assertFalse(contains(self.outer, ([1, 2, 3], [11, 8, 7])))

    def test_margin_must_hold_at_each_wall_without_rounding(self):
        inner = ([1, 2, 3], [9, 8, 7])
        self.assertTrue(contains(self.outer, self.outer))
        self.assertTrue(contains(self.outer, inner, margin_mm=1))
        self.assertFalse(contains(self.outer, inner, margin_mm=1.000001))
        self.assertFalse(
            contains(self.outer, ([0.999999, 2, 3], [8, 8, 7]), margin_mm=1)
        )

    def test_rejects_wall_margin_deficit_below_a_rounding_step(self):
        outer = ((1e-16, 0, 0), (200, 200, 200))
        inner = ((2, 2, 2), (100, 100, 100))
        self.assertFalse(contains(outer, inner, margin_mm=2))

    def test_rejects_nonpositive_or_nonfinite_bounds(self):
        for invalid in (
            ([-1, 0, 0], [0, 1, 0]),
            ([3, 0, 0], [0, 1, 1]),
            ([0, 0, 0], [1, 1, float("inf")]),
            ([0, 0, 0], [1, 1]),
            {"low": (0, 0, 0), "high": (1, 1, 1)},
        ):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    overlap_mm3(self.outer, invalid)
                with self.assertRaises(ValueError):
                    contains(invalid, self.outer)

    def test_rejects_negative_or_nonfinite_containment_margin(self):
        for margin in (-0.1, float("nan"), float("inf")):
            with self.subTest(margin=margin):
                with self.assertRaises(ValueError):
                    contains(self.outer, self.outer, margin)

    def test_rejects_an_overlap_volume_outside_the_float_range(self):
        for edge in (1e-200, 1e200):
            with self.subTest(edge=edge):
                box = ((0, 0, 0), (edge, edge, edge))
                with self.assertRaises(ValueError):
                    overlap_mm3(box, box)


class ScrewStackTests(unittest.TestCase):
    def test_subtracts_asymmetric_stack_thicknesses_from_screw_lengths(self):
        report = screw_stack(25, 10, (10, 12), (2, 4), 5, 1)
        self.assertEqual(report["engagement_mm"], (8, 8))
        self.assertEqual(report["tip_gap_mm"], 9)
        self.assertTrue(report["passed"])
        self.assertEqual(report["failures"], ())

    def test_insufficient_engagement_on_either_end_fails(self):
        for stacks, failing_end in (((4, 1), 1), ((1, 4), 2)):
            with self.subTest(stacks=stacks):
                report = screw_stack(25, 10, (8, 8), stacks, 5, 1)
                self.assertEqual(
                    report["failures"], (f"end_{failing_end}_insufficient_engagement",)
                )
                self.assertFalse(report["passed"])

    def test_screw_that_does_not_reach_spacer_has_zero_engagement(self):
        report = screw_stack(25, 10, (2, 8), (3, 2), 4, 1)
        self.assertEqual(report["engagement_mm"], (0, 6))
        self.assertEqual(report["tip_gap_mm"], 19)
        self.assertFalse(report["passed"])

    def test_reaching_or_exceeding_blind_thread_depth_fails(self):
        for length in (12, 13):
            with self.subTest(length=length):
                report = screw_stack(25, 10, (length, 9), (2, 2), 4, 1)
                self.assertEqual(report["failures"], ("end_1_thread_bottoming",))
                self.assertFalse(report["passed"])

    def test_opposing_tip_contact_and_interpenetration_fail(self):
        for spacer in (15, 16):
            with self.subTest(spacer=spacer):
                report = screw_stack(spacer, 10, (10, 10), (2, 2), 4, 0)
                self.assertEqual(report["tip_gap_mm"], spacer - 16)
                self.assertEqual(report["failures"], ("opposing_tip_contact",))
                self.assertFalse(report["passed"])

    def test_exact_positive_tip_gap_and_engagement_limits_pass(self):
        self.assertTrue(screw_stack(17, 10, (10, 10), (2, 2), 8, 1)["passed"])
        self.assertFalse(
            screw_stack(16.99999, 10, (10, 10), (2, 2), 8, 1)["passed"]
        )

    def test_reports_engagement_deficit_below_a_rounding_step(self):
        report = screw_stack(25, 10, (8, 8), (2.0000000000000004, 2), 6, 0)
        self.assertFalse(report["passed"])
        self.assertEqual(report["failures"], ("end_1_insufficient_engagement",))

    def test_reports_opposing_tip_gap_deficit_below_a_rounding_step(self):
        stacks = (0.1, 0.8999999999999999)
        report = screw_stack(25, 10, (10, 10), stacks, 1, 6)
        self.assertFalse(report["passed"])
        self.assertEqual(report["failures"], ("insufficient_tip_gap",))

        report = screw_stack(25, 18, (18, 8), stacks, 1, 0)
        self.assertLess(report["tip_gap_mm"], 0)
        self.assertEqual(report["failures"], ("opposing_tip_contact",))

    def test_accepts_a_positive_thread_bottom_gap_below_a_rounding_step(self):
        report = screw_stack(25, 10, (10, 8), (1e-20, 2), 1, 0)
        self.assertTrue(report["passed"])

    def test_rejects_malformed_or_impossible_stack_dimensions(self):
        for args in (
            (0, 10, (10, 10), (2, 2), 4, 1),
            (25, 26, (10, 10), (2, 2), 4, 1),
            (25, 0, (10, 10), (2, 2), 4, 1),
            (25, 10, (10,), (2, 2), 4, 1),
            (25, 10, (10, 0), (2, 2), 4, 1),
            (25, 10, (10, 10), (2, -1), 4, 1),
            (25, 10, (10, 10), (2, float("nan")), 4, 1),
            (25, 10, (10, 10), (2, 2), -1, 1),
            (25, 10, (10, 10), (2, 2), 4, -0.1),
        ):
            with self.subTest(args=args):
                with self.assertRaises(ValueError):
                    screw_stack(*args)


class RouteBudgetTests(unittest.TestCase):
    def test_sums_3d_euclidean_segments_and_slack_in_mm(self):
        points = [(-1, 0, 0), (2, 4, 0), (2, 4, 12)]
        report = route_budget(points, available_mm=19, slack_allowance_mm=2)
        self.assertEqual(report, {
            "path_length_mm": 17,
            "required_mm": 19,
            "remaining_mm": 0,
            "passed": True,
        })

    def test_too_short_cable_fails_without_rounding(self):
        points = [(0, 0, 0), (0, 3, 4)]
        report = route_budget(points, available_mm=5.999999, slack_allowance_mm=1)
        self.assertEqual(report["required_mm"], 6)
        self.assertLess(report["remaining_mm"], 0)
        self.assertFalse(report["passed"])

    def test_small_slack_is_charged_to_an_exactly_used_budget(self):
        report = route_budget([(0, 0, 0), (100, 0, 0)], 100, 1e-20)
        self.assertEqual(report["remaining_mm"], -1e-20)
        self.assertFalse(report["passed"])

    def test_slightly_diagonal_segment_cannot_pass_an_axis_aligned_budget(self):
        report = route_budget([(0, 0, 0), (100, 1e-7, 0)], 100)
        self.assertFalse(report["passed"])
        self.assertLess(report["remaining_mm"], 0)

    def test_axis_aligned_segments_keep_exact_budget_after_cancellation(self):
        points = [(1e-20, 0, 0), (100, 0, 0), (100, 1e-20, 0)]
        report = route_budget(points, 100)
        self.assertTrue(report["passed"])
        self.assertEqual(report["remaining_mm"], 0)

    def test_closed_service_loop_has_positive_length(self):
        report = route_budget([(0, 0, 0), (0, 3, 4), (0, 0, 0)], 10)
        self.assertEqual(report["path_length_mm"], 10)
        self.assertTrue(report["passed"])

    def test_rejects_routes_without_a_nonzero_segment_between_each_point(self):
        for points in (
            [],
            [(0, 0, 0)],
            [(0, 0, 0), (0, 0, 0), (1, 2, 3)],
        ):
            with self.subTest(points=points):
                with self.assertRaises(ValueError):
                    route_budget(points, 100)

    def test_rejects_malformed_points_and_budget(self):
        points = [(0, 0, 0), (1, 2, 3)]
        for route, available, slack in (
            ([(0, 0, 0), (1, 2)], 100, 0),
            ([(0, 0, 0), (1, float("inf"), 3)], 100, 0),
            (points, -1, 0),
            (points, float("nan"), 0),
            (points, 100, -1),
            (points, 100, float("inf")),
            ([(-1e308, 0, 0), (1e308, 0, 0)], 1e308, 0),
            ([(0, 0, 0), (1e308, 0, 0)], 1e308, 1e308),
        ):
            with self.subTest(route=route, available=available, slack=slack):
                with self.assertRaises(ValueError):
                    route_budget(route, available, slack)
