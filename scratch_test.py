from google.adk.workflow import Workflow, START, Edge, FunctionNode
def step1(x): return x
def step2(x): return x

try:
    s1 = FunctionNode(func=step1)
    s2 = FunctionNode(func=step2)
    edges = [
        Edge(from_node=START, to_node=s1),
        Edge(from_node=s1, to_node=s2, route="valid")
    ]
    wf = Workflow(name="test", edges=edges)
    print("Workflow created successfully with explicit FunctionNode and Edge!")
except Exception as e:
    import traceback
    traceback.print_exc()
