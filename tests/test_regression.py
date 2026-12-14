"""控制流、目标程序与有独立预期值的随机差分回归。"""

import random
import unittest

from src.codegen.target_instr import TargetInstruction, TargetProgram
from src.diagnostic import DiagnosticReporter
from src.optimizer.reg_allocator import GraphColoringAllocator, InterferenceGraph
from src.pipeline.runner import PipelineRunner
from src.vm.virtual_machine import VirtualMachine


class Regression(unittest.TestCase):
    def test_flow(self):
        for body in ("if(false)x=1;", "while(false){x=1;}", "{int x=1;}"):
            r = PipelineRunner().run("int x;" + body)
            self.assertFalse(r.symbol_table.lookup("x").is_initialized)
            self.assertIsNotNone(PipelineRunner().run("int x;" + body + "print(x);").failure)
        for body in ("if(true)x=3;", "if(1+2*3==7)x=3;", "bool b=false;if(b)x=4;else x=3;"):
            r = PipelineRunner().run("int x;" + body + "print(x);")
            self.assertTrue(r.symbol_table.lookup("x").is_initialized)
            self.assertEqual(r.vm_result.stdout, "3")
        self.assertEqual(
            PipelineRunner().run("bool b;print(false&&b);if(false)print(b);").vm_result.stdout, "0"
        )
        self.assertIsNotNone(PipelineRunner().run("if(false)print(true+1);").failure)

    def test_body(self):
        for prefix in ("if(true)", "while(false)", "if(true);else"):
            self.assertIn(
                "Declaration requires",
                str(PipelineRunner().compile(prefix + " int x;").failure.error),
            )

    def test_limit(self):
        graph = InterferenceGraph()
        for i in range(9):
            for j in range(i):
                graph.add_edge(str(i), str(j))
        alloc = GraphColoringAllocator(graph)
        self.assertEqual(len(set(alloc.allocate().values())), 9)
        for k in [0, 8]:
            with self.assertRaises(ValueError):
                alloc.allocate(k)
        for code in [
            [TargetInstruction("LABEL", "L")] * 2,
            [TargetInstruction("JMP", "X")],
            [TargetInstruction("ADD", "R0", 1)],
        ]:
            with self.assertRaises(RuntimeError):
                VirtualMachine().run(TargetProgram(code))

    def test_assembly(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from src.pipeline.artifacts import export_artifacts

        for path in (Path(__file__).parent / "correct").glob("*.mc"):
            source = path.read_text(encoding="utf-8")
            raw = PipelineRunner().run(source)
            opt = PipelineRunner().run(source, optimize=True)
            self.assertEqual(raw.target_prog.instructions, opt.target_prog_raw.instructions)
            self.assertEqual(raw.vm_result.cycles, opt.raw_vm_cycles)
            with TemporaryDirectory() as folder:
                export_artifacts(opt, folder, "目标")
                self.assertEqual(
                    (Path(folder) / "目标.asm").read_text(encoding="utf-8"),
                    opt.target_prog.to_string() + "\n",
                )
                self.assertEqual(VirtualMachine().run(opt.target_prog).stdout, raw.vm_result.stdout)

    def test_mapping(self):
        for opt in [True, False]:
            s = "print(2);\nprint(4/0);"
            r = PipelineRunner().run(s, "错误.mc", opt)
            diag = DiagnosticReporter.report_exception(r.failure.error, s, r.filename)
            self.assertIn("错误.mc:2:8", diag)
            self.assertIn("print(4/0)", diag)
            self.assertIsInstance(
                PipelineRunner(50).run("while(true);", optimize=opt).failure.error, TimeoutError
            )

    def test_differential(self):
        rng = random.Random(12014)
        for i in range(500):
            a, b, n, d = (
                rng.randint(-80, 80),
                rng.randint(-9, 9),
                rng.randrange(9),
                rng.randrange(6),
            )
            s = f"int x={a};int j=0;while(j<{n}){{if(j*2<{n}) x=x+{b};else x=x-3;j=j+1;}}print(x);print(x/{d});"
            x = a + sum(b if j * 2 < n else -3 for j in range(n))
            expected = [str(x)]
            if d:
                expected.append(str(int(x / d)))
            for opt in [False, True]:
                r = PipelineRunner().compile(s, optimize=opt)
                self.assertIsNone(r.failure, s)
                vm = VirtualMachine(1000)
                if d:
                    self.assertTrue(vm.run(r.target_prog).halted_normally)
                else:
                    with self.assertRaisesRegex(RuntimeError, "Division by zero"):
                        vm.run(r.target_prog)
                self.assertEqual(vm.output_buffer, expected, s)
