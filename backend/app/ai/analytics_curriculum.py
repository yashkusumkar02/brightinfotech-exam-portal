"""DRISHTI Data Analytics Curriculum Roadmap, Concept Registry & Strict AST Validator."""

import ast
import re
from typing import Any, Dict, List, Optional, Tuple

ANALYTICS_LIBRARIES = [
    {"id": "python_foundation", "label": "Python Foundation"},
    {"id": "numpy", "label": "NumPy"},
    {"id": "pandas", "label": "Pandas"},
    {"id": "matplotlib", "label": "Matplotlib"},
    {"id": "seaborn", "label": "Seaborn"},
    {"id": "projects", "label": "Real-World Projects"},
]

ANALYTICS_PRACTICE_LEVELS = [
    {"id": "learn_understand", "label": "Learn & Understand", "order": 1},
    {"id": "guided_coding", "label": "Guided Coding", "order": 2},
    {"id": "independent_coding", "label": "Independent Coding", "order": 3},
    {"id": "real_world", "label": "Real-World Application", "order": 4},
]

ANALYTICS_QUESTION_TYPES = [
    "mcq",
    "output_prediction",
    "identify_code",
    "fill_blanks",
    "debugging",
    "guided_coding",
    "independent_coding",
    "dataset_analysis",
    "visualization",
]

TOPIC_STATUSES = [
    "not_taught",
    "currently_teaching",
    "taught",
    "available_for_practice",
    "archived",
]

# Master Curriculum Template: Python for Data Analytics
# Every module/topic starts UNPUBLISHED / NOT_TAUGHT unless instructor publishes it.
DEFAULT_COURSE_TEMPLATE: Dict[str, Any] = {
    "slug": "python-for-data-analytics",
    "title": "Python for Data Analytics",
    "description": (
        "Step-by-step beginner curriculum moving from Python structured lists to NumPy arrays, "
        "Pandas DataFrames, Matplotlib/Seaborn visual analysis, and real-world analytics projects."
    ),
    "modules": [
        {
            "slug": "stage-1-python-data-handling",
            "title": "Stage 1: Python Data Handling Foundation",
            "library": "python_foundation",
            "stage_number": 1,
            "description": "Learn lists, indexing, slicing, nested 2D rows/columns, and structured calculations before NumPy.",
            "lessons": [
                {
                    "slug": "python-lists-structured-data",
                    "title": "Lists, 2D Nested Lists & Structured Data",
                    "learning_objectives": [
                        "Create and access 1D Python lists using positive and negative indices",
                        "Slice ranges from lists without modifying original values",
                        "Understand 2D nested lists as rows and columns of tabular data",
                    ],
                    "concept_what": "A Python list stores an ordered collection of items inside square brackets []. Nested lists store rows inside an outer list, forming a table.",
                    "concept_why": "Data in spreadsheets and datasets is arranged in rows and columns. Lists are the building block for understanding arrays and tables.",
                    "concept_when": "Use lists whenever you want to hold marks of a class, daily temperatures, or rows of numbers before introducing NumPy.",
                    "analogy": "Think of a 1D list as a row of numbered lockers (0, 1, 2...), and a 2D nested list as an apartment building with floor numbers (rows) and room numbers (columns).",
                    "example_code": "arr = [\n    [10, 20, 30],\n    [40, 50, 60],\n    [70, 80, 90]\n]\nprint(arr[0])\nprint(arr[1][2])",
                    "example_expected_output": "[10, 20, 30]\n60",
                    "line_explanations": [
                        {"line": 1, "code": "arr = [ ... ]", "explanation": "Creates a 2D nested list with 3 rows and 3 columns."},
                        {"line": 6, "code": "print(arr[0])", "explanation": "Index 0 selects the entire first row: [10, 20, 30]."},
                        {"line": 7, "code": "print(arr[1][2])", "explanation": "Row index 1 ([40, 50, 60]) and column index 2 gives 60."},
                    ],
                    "predict_code": "marks = [75, 82, 91, 68]\nprint(marks[1:3])",
                    "predict_options": ["[82, 91]", "[75, 82, 91]", "[82, 91, 68]", "[91, 68]"],
                    "predict_answer": "[82, 91]",
                    "predict_explanation": "Slicing marks[1:3] starts at index 1 (82) and stops before index 3, returning [82, 91].",
                    "summary_takeaways": [
                        "Indices always begin at 0.",
                        "In 2D lists arr[row][col], the first bracket picks the row and the second picks the column.",
                        "Slicing start:stop includes start and excludes stop.",
                    ],
                    "common_mistakes": [
                        "Forgetting that index 1 is the second element, not the first.",
                        "Confusing arr[1][2] (row 1, col 2) with column-first order.",
                    ],
                    "topics": [
                        {
                            "name": "Python Lists & Creation",
                            "allowed_functions": ["print", "len", "sum", "min", "max"],
                            "allowed_concepts": ["lists", "1d_lists", "print", "variables"],
                        },
                        {
                            "name": "List Indexing & Slicing",
                            "allowed_functions": ["print", "len"],
                            "allowed_concepts": ["lists", "indexing", "slicing", "negative_indexing"],
                        },
                        {
                            "name": "Nested Lists & Structured Rows/Columns",
                            "allowed_functions": ["print", "len", "sum", "range"],
                            "allowed_concepts": ["lists", "nested_lists", "indexing", "2d_data", "for_loop"],
                        },
                    ],
                }
            ],
        },
        {
            "slug": "stage-2-numpy-intro",
            "title": "Module 1: Introduction to NumPy",
            "library": "numpy",
            "stage_number": 2,
            "description": "What NumPy is, lists vs arrays, importing numpy as np, and creating 1D/2D arrays with np.array().",
            "lessons": [
                {
                    "slug": "numpy-intro-1d-2d",
                    "title": "Creating 1D & 2D Arrays with np.array()",
                    "learning_objectives": [
                        "Import NumPy using the standard alias import numpy as np",
                        "Convert Python lists into 1D and 2D NumPy arrays using np.array()",
                        "Understand why NumPy arrays are faster and cleaner for numerical data than plain lists",
                    ],
                    "concept_what": "NumPy (Numerical Python) gives us the ndarray — a fast, structured grid for storing numbers of the same type.",
                    "concept_why": "Python lists store general items slowly one by one; NumPy arrays process thousands of numeric measurements efficiently in one grid.",
                    "concept_when": "Start every numerical analysis script by importing numpy as np and placing your numbers inside np.array().",
                    "analogy": "A Python list is like a carry bag holding mixed items; a NumPy array is like a neatly labeled egg carton where every slot holds the same type of item in fixed rows.",
                    "example_code": "import numpy as np\n\narr = np.array([10, 20, 30, 40])\nprint(arr)\nprint(type(arr))",
                    "example_expected_output": "[10 20 30 40]\n<class 'numpy.ndarray'>",
                    "line_explanations": [
                        {"line": 1, "code": "import numpy as np", "explanation": "Loads the NumPy library and gives it the short nickname np."},
                        {"line": 3, "code": "arr = np.array([10, 20, 30, 40])", "explanation": "Creates a 1D NumPy array from a list of four integers."},
                        {"line": 4, "code": "print(arr)", "explanation": "Displays the array without commas between items."},
                    ],
                    "predict_code": "import numpy as np\ngrid = np.array([[1, 2], [3, 4]])\nprint(grid)",
                    "predict_options": ["[[1 2]\n [3 4]]", "[[1, 2], [3, 4]]", "[1 2 3 4]", "Error"],
                    "predict_answer": "[[1 2]\n [3 4]]",
                    "predict_explanation": "np.array() prints 2D arrays neatly as aligned rows separated by spaces rather than commas.",
                    "summary_takeaways": [
                        "Always write import numpy as np at the top.",
                        "Pass a single list to np.array([...]) for 1D and nested lists np.array([[...], [...]]) for 2D.",
                    ],
                    "common_mistakes": [
                        "Writing np.array(10, 20, 30) instead of wrapping items in brackets np.array([10, 20, 30]).",
                    ],
                    "topics": [
                        {
                            "name": "Introduction to NumPy & np.array()",
                            "allowed_functions": ["np.array", "print", "type"],
                            "allowed_concepts": ["numpy_import", "1d_array", "2d_array", "np_array"],
                        }
                    ],
                }
            ],
        },
        {
            "slug": "stage-2-numpy-creation",
            "title": "Module 2: Array Creation",
            "library": "numpy",
            "stage_number": 2,
            "description": "Create filled and sequenced arrays using np.array(), np.zeros(), np.ones(), np.arange(), and np.linspace().",
            "lessons": [
                {
                    "slug": "numpy-array-creation",
                    "title": "zeros, ones, arange & linspace",
                    "learning_objectives": [
                        "Generate placeholder arrays with np.zeros() and np.ones()",
                        "Create stepped number sequences using np.arange(start, stop, step)",
                        "Generate evenly spaced intervals with np.linspace(start, stop, count)",
                    ],
                    "concept_what": "Instead of typing 100 numbers manually, NumPy provides helper functions to generate patterns automatically.",
                    "concept_why": "In analytics we constantly initialize empty score tables (zeros), flags (ones), ID ranges (arange), or axis ticks (linspace).",
                    "concept_when": "Use zeros/ones for fixed-size grids, arange for integer steps, and linspace when you know the exact number of points needed.",
                    "analogy": "np.arange is like stepping by fixed distance (every 2 km); np.linspace is like dividing a 10 km road into 5 equal checkpoints.",
                    "example_code": "import numpy as np\n\na = np.zeros(4)\nb = np.arange(2, 10, 2)\nprint(a)\nprint(b)",
                    "example_expected_output": "[0. 0. 0. 0.]\n[2 4 6 8]",
                    "line_explanations": [
                        {"line": 3, "code": "a = np.zeros(4)", "explanation": "Creates 4 zeros (by default decimal floats 0.)."},
                        {"line": 4, "code": "b = np.arange(2, 10, 2)", "explanation": "Starts at 2, steps by 2, stops before 10 -> [2 4 6 8]."},
                    ],
                    "predict_code": "import numpy as np\nprint(np.ones(3))",
                    "predict_options": ["[1. 1. 1.]", "[1, 1, 1]", "[0. 0. 0.]", "[3]"],
                    "predict_answer": "[1. 1. 1.]",
                    "predict_explanation": "np.ones(3) creates an array of three float ones: [1. 1. 1.].",
                    "summary_takeaways": [
                        "np.zeros((r, c)) and np.ones((r, c)) accept a tuple for 2D shapes.",
                        "np.arange stops BEFORE stop; np.linspace INCLUDES both endpoints by default.",
                    ],
                    "common_mistakes": [
                        "Passing np.zeros(2, 3) without inner parentheses instead of np.zeros((2, 3)).",
                    ],
                    "topics": [
                        {
                            "name": "Array Creation",
                            "allowed_functions": ["np.array", "np.zeros", "np.ones", "np.arange", "np.linspace", "print"],
                            "allowed_concepts": ["numpy_import", "array_creation", "1d_array", "2d_array"],
                        }
                    ],
                }
            ],
        },
        {
            "slug": "stage-2-numpy-attributes",
            "title": "Module 3: Array Attributes",
            "library": "numpy",
            "stage_number": 2,
            "description": "Inspect array structure safely with shape, ndim, size, and dtype.",
            "lessons": [
                {
                    "slug": "numpy-attributes",
                    "title": "Inspecting shape, ndim, size, and dtype",
                    "learning_objectives": [
                        "Check dimensions using arr.ndim and dimensions tuple using arr.shape",
                        "Count total elements with arr.size and inspect numeric storage type with arr.dtype",
                    ],
                    "concept_what": "Array attributes describe the structure of an array without looping through it.",
                    "concept_why": "Before computing on any dataset grid, analysts check shape (rows, cols) to confirm data loaded properly.",
                    "concept_when": "Always print arr.shape and arr.dtype when inspecting unfamiliar arrays.",
                    "analogy": "Inspecting attributes is like reading the label on a shipping box: dimensions (shape), number of axes (ndim), item count (size), and material (dtype).",
                    "example_code": "import numpy as np\n\narr = np.array([[10, 20, 30], [40, 50, 60]])\nprint(arr.shape)\nprint(arr.ndim)\nprint(arr.size)",
                    "example_expected_output": "(2, 3)\n2\n6",
                    "line_explanations": [
                        {"line": 4, "code": "print(arr.shape)", "explanation": "Shows (2, 3): 2 rows and 3 columns."},
                        {"line": 5, "code": "print(arr.ndim)", "explanation": "Shows 2 because it is a 2-dimensional table."},
                        {"line": 6, "code": "print(arr.size)", "explanation": "Shows 6 total numbers (2 x 3 = 6)."},
                    ],
                    "predict_code": "import numpy as np\nx = np.array([5, 10, 15, 20])\nprint(x.ndim, x.size)",
                    "predict_options": ["1 4", "2 4", "4 1", "(4,) 4"],
                    "predict_answer": "1 4",
                    "predict_explanation": "x is a 1D array with 4 items, so x.ndim is 1 and x.size is 4.",
                    "summary_takeaways": [
                        "shape, ndim, size, and dtype are attributes — do NOT put () after them.",
                    ],
                    "common_mistakes": [
                        "Writing arr.shape() with parentheses raises TypeError: 'tuple' object is not callable.",
                    ],
                    "topics": [
                        {
                            "name": "Array Attributes",
                            "allowed_functions": ["np.array", "np.zeros", "np.ones", "np.arange", "shape", "ndim", "size", "dtype", "print"],
                            "allowed_concepts": ["numpy_import", "array_attributes", "1d_array", "2d_array"],
                        }
                    ],
                }
            ],
        },
        {
            "slug": "stage-2-numpy-indexing-slicing",
            "title": "Module 4: Indexing and Slicing",
            "library": "numpy",
            "stage_number": 2,
            "description": "Positive/negative indexing, 1D slicing, 2D row/column selection.",
            "lessons": [
                {
                    "slug": "numpy-indexing-slicing",
                    "title": "1D & 2D Array Indexing and Slicing",
                    "learning_objectives": [
                        "Pick single elements using positive and negative indices",
                        "Slice sub-arrays in 1D and select specific rows/columns in 2D arrays",
                    ],
                    "concept_what": "Indexing fetches a single slot; slicing cuts out a window of rows or columns.",
                    "concept_why": "Real datasets contain extra rows and columns — slicing lets you isolate just the columns you want.",
                    "concept_when": "Use arr[i] for one element, arr[start:stop] for a range, and arr[row, col] in 2D grids.",
                    "analogy": "Like highlighting a specific cell or selecting an entire column in Excel.",
                    "example_code": "import numpy as np\n\narr = np.array([10, 20, 30, 40])\nprint(arr[1])\nprint(arr[-1])\nprint(arr[1:3])",
                    "example_expected_output": "20\n40\n[20 30]",
                    "line_explanations": [
                        {"line": 4, "code": "print(arr[1])", "explanation": "Index 1 selects the second value: 20."},
                        {"line": 5, "code": "print(arr[-1])", "explanation": "Negative index -1 picks the last element: 40."},
                        {"line": 6, "code": "print(arr[1:3])", "explanation": "Slices index 1 up to (not including) index 3 -> [20 30]."},
                    ],
                    "predict_code": "import numpy as np\nm = np.array([[1, 2, 3], [4, 5, 6]])\nprint(m[1, 2])",
                    "predict_options": ["6", "5", "3", "2"],
                    "predict_answer": "6",
                    "predict_explanation": "Row index 1 is [4, 5, 6] and column index 2 is 6.",
                    "summary_takeaways": [
                        "2D slicing uses arr[row_slice, col_slice], e.g. arr[:, 1] grabs column 1 across all rows.",
                    ],
                    "common_mistakes": [
                        "Confusing arr[1:3] (stops at index 2) with inclusive stop.",
                    ],
                    "topics": [
                        {
                            "name": "Indexing",
                            "allowed_functions": ["np.array", "np.arange", "print"],
                            "allowed_concepts": ["numpy_import", "indexing", "negative_indexing", "2d_indexing"],
                        },
                        {
                            "name": "Slicing",
                            "allowed_functions": ["np.array", "np.arange", "print"],
                            "allowed_concepts": ["numpy_import", "slicing", "2d_slicing", "row_col_selection"],
                        },
                    ],
                }
            ],
        },
        {
            "slug": "stage-2-numpy-reshape",
            "title": "Module 5: Reshaping Arrays",
            "library": "numpy",
            "stage_number": 2,
            "description": "Use reshape() to convert 1D arrays to 2D grids while preserving total size.",
            "lessons": [
                {
                    "slug": "numpy-reshape",
                    "title": "Reshaping 1D Arrays into 2D Grids",
                    "learning_objectives": [
                        "Convert a 1D sequence into rows and columns with .reshape(rows, cols)",
                        "Verify reshape compatibility: rows * cols must equal arr.size",
                    ],
                    "concept_what": "reshape() rearranges the same numbers into a new number of rows and columns.",
                    "concept_why": "Sensor logs or flat lists often arrive as 1D sequences and must be shaped into tables (rows x columns).",
                    "concept_when": "When you have 6 elements and want a 2x3 or 3x2 table.",
                    "analogy": "Taking 12 chairs out of one long row and arranging them into 3 rows of 4 chairs.",
                    "example_code": "import numpy as np\n\narr = np.arange(1, 7)\ngrid = arr.reshape(2, 3)\nprint(grid)",
                    "example_expected_output": "[[1 2 3]\n [4 5 6]]",
                    "line_explanations": [
                        {"line": 3, "code": "arr = np.arange(1, 7)", "explanation": "Generates [1 2 3 4 5 6] (6 elements)."},
                        {"line": 4, "code": "grid = arr.reshape(2, 3)", "explanation": "Rearranges 6 items into 2 rows and 3 columns (2 x 3 = 6)."},
                    ],
                    "predict_code": "import numpy as np\na = np.arange(4).reshape(2, 2)\nprint(a.shape)",
                    "predict_options": ["(2, 2)", "(4,)", "(1, 4)", "Error"],
                    "predict_answer": "(2, 2)",
                    "predict_explanation": "4 elements reshaped into (2, 2) produces shape (2, 2).",
                    "summary_takeaways": [
                        "New rows x columns MUST equal total array size.",
                    ],
                    "common_mistakes": [
                        "Trying to reshape 5 elements into (2, 3) which expects 6 elements.",
                    ],
                    "topics": [
                        {
                            "name": "Reshape",
                            "allowed_functions": ["np.array", "np.arange", "reshape", "shape", "size", "print"],
                            "allowed_concepts": ["numpy_import", "reshape", "1d_to_2d"],
                        }
                    ],
                }
            ],
        },
        {
            "slug": "stage-2-numpy-operations",
            "title": "Module 6: Array Operations",
            "library": "numpy",
            "stage_number": 2,
            "description": "Element-wise addition, subtraction, multiplication, division, and scalar operations.",
            "lessons": [
                {
                    "slug": "numpy-array-ops",
                    "title": "Element-Wise & Scalar Arithmetic",
                    "learning_objectives": [
                        "Add, subtract, multiply, and divide two equal-shape arrays element by element",
                        "Apply a scalar number (e.g. arr + 5 or arr * 2) across every item without a loop",
                    ],
                    "concept_what": "Arithmetic operators (+, -, *, /) operate on every matching slot simultaneously.",
                    "concept_why": "You can add 5 bonus marks to 1000 students with scores + 5 instead of writing a slow for loop.",
                    "concept_when": "Whenever updating or combining matching columns/arrays.",
                    "analogy": "Giving every student in the class +5 grace marks at the same time.",
                    "example_code": "import numpy as np\n\na = np.array([10, 20, 30])\nprint(a + 5)\nprint(a * 2)",
                    "example_expected_output": "[15 25 35]\n[20 40 60]",
                    "line_explanations": [
                        {"line": 4, "code": "print(a + 5)", "explanation": "Adds 5 to every item: 10+5, 20+5, 30+5."},
                        {"line": 5, "code": "print(a * 2)", "explanation": "Multiplies each element by 2."},
                    ],
                    "predict_code": "import numpy as np\nx = np.array([2, 4, 6])\ny = np.array([1, 2, 3])\nprint(x + y)",
                    "predict_options": ["[3 6 9]", "[2 4 6 1 2 3]", "[1 2 3]", "Error"],
                    "predict_answer": "[3 6 9]",
                    "predict_explanation": "NumPy adds matching positions: 2+1=3, 4+2=6, 6+3=9.",
                    "summary_takeaways": [
                        "Unlike Python lists where + joins lists, NumPy + adds numbers element by element.",
                    ],
                    "common_mistakes": [
                        "Expecting np.array([1, 2]) + np.array([3, 4]) to concatenate into [1, 2, 3, 4].",
                    ],
                    "topics": [
                        {
                            "name": "Array Operations",
                            "allowed_functions": ["np.array", "np.arange", "print"],
                            "allowed_concepts": ["numpy_import", "elementwise_ops", "scalar_ops"],
                        }
                    ],
                }
            ],
        },
        {
            "slug": "stage-2-numpy-stats",
            "title": "Module 7: Statistical Operations",
            "library": "numpy",
            "stage_number": 2,
            "description": "Compute sum(), mean(), min(), max(), std(), and axis operations after basics.",
            "lessons": [
                {
                    "slug": "numpy-statistical-ops",
                    "title": "sum, mean, min, max, std & Axis Summary",
                    "learning_objectives": [
                        "Summarize an array using np.sum(), np.mean(), np.min(), np.max(), np.std()",
                        "Apply axis=0 (down columns) and axis=1 (across rows) aggregations on 2D tables",
                    ],
                    "concept_what": "Statistical summaries boil an entire grid of values down to meaningful totals, averages, and spreads.",
                    "concept_why": "Analysts report average sales, highest score, lowest temperature, and consistency (std) in seconds.",
                    "concept_when": "When summarizing numeric scores, prices, or measurements.",
                    "analogy": "Calculating the class average, highest topper score, and total marks on a marksheet.",
                    "example_code": "import numpy as np\n\nscores = np.array([70, 80, 90])\nprint(np.sum(scores))\nprint(np.mean(scores))",
                    "example_expected_output": "240\n80.0",
                    "line_explanations": [
                        {"line": 4, "code": "print(np.sum(scores))", "explanation": "Sums all values: 70 + 80 + 90 = 240."},
                        {"line": 5, "code": "print(np.mean(scores))", "explanation": "Calculates arithmetic mean: 240 / 3 = 80.0."},
                    ],
                    "predict_code": "import numpy as np\narr = np.array([4, 9, 2, 7])\nprint(np.min(arr), np.max(arr))",
                    "predict_options": ["2 9", "4 7", "9 2", "22 4"],
                    "predict_answer": "2 9",
                    "predict_explanation": "Minimum element is 2 and maximum element is 9.",
                    "summary_takeaways": [
                        "axis=0 summarizes vertically down each column; axis=1 summarizes horizontally across each row.",
                    ],
                    "common_mistakes": [
                        "Mixing up axis=0 (column-wise) and axis=1 (row-wise).",
                    ],
                    "topics": [
                        {
                            "name": "Statistical Operations",
                            "allowed_functions": ["np.array", "np.sum", "np.mean", "np.min", "np.max", "np.std", "sum", "mean", "min", "max", "std", "print"],
                            "allowed_concepts": ["numpy_import", "statistics", "axis_aggregation"],
                        }
                    ],
                }
            ],
        },
        {
            "slug": "stage-2-numpy-advanced",
            "title": "Module 8: Advanced NumPy",
            "library": "numpy",
            "stage_number": 2,
            "description": "Broadcasting, boolean indexing, filtering, sorting, and random number generation.",
            "lessons": [
                {
                    "slug": "numpy-boolean-sorting",
                    "title": "Boolean Filtering, Sorting, Broadcasting & Random",
                    "learning_objectives": [
                        "Filter array elements cleanly using boolean conditions (arr[arr > 50])",
                        "Sort arrays with np.sort() and generate controlled random samples",
                    ],
                    "concept_what": "Boolean indexing keeps only values matching a True/False condition.",
                    "concept_why": "Quickly find all passing scores (>= 40) or above-average temperatures in one expression.",
                    "concept_when": "Only after arrays, indexing, and operations are fully mastered.",
                    "analogy": "Putting a filter sieve over numbers so only numbers matching your rule pass through.",
                    "example_code": "import numpy as np\n\narr = np.array([35, 62, 48, 80])\npassed = arr[arr >= 50]\nprint(np.sort(passed))",
                    "example_expected_output": "[62 80]",
                    "line_explanations": [
                        {"line": 4, "code": "passed = arr[arr >= 50]", "explanation": "Keeps only numbers >= 50."},
                        {"line": 5, "code": "print(np.sort(passed))", "explanation": "Sorts matching values in ascending order."},
                    ],
                    "predict_code": "import numpy as np\na = np.array([10, 5, 20])\nprint(a[a > 8])",
                    "predict_options": ["[10 20]", "[5]", "[True False True]", "[20 10]"],
                    "predict_answer": "[10 20]",
                    "predict_explanation": "Only 10 and 20 are strictly greater than 8.",
                    "summary_takeaways": [
                        "Boolean masks always match the shape of the array being filtered.",
                    ],
                    "common_mistakes": [
                        "Using Python 'and'/'or' instead of '&'/'|' for NumPy conditions.",
                    ],
                    "topics": [
                        {
                            "name": "Boolean Indexing & Filtering",
                            "allowed_functions": ["np.array", "np.sort", "np.where", "print"],
                            "allowed_concepts": ["numpy_import", "boolean_indexing", "filtering", "sorting", "broadcasting"],
                        },
                        {
                            "name": "Random Number Generation",
                            "allowed_functions": ["np.array", "np.random", "np.random.seed", "np.random.randint", "print"],
                            "allowed_concepts": ["numpy_import", "random_generation"],
                        },
                    ],
                }
            ],
        },
        {
            "slug": "stage-3-pandas-basics",
            "title": "Stage 3A: Pandas Series, DataFrames & Exploration",
            "library": "pandas",
            "stage_number": 3,
            "description": "Introduction to Pandas, Series, DataFrames, head(), tail(), sample(), info(), describe().",
            "lessons": [
                {
                    "slug": "pandas-series-dataframe",
                    "title": "Series, DataFrame Creation & Exploring Tables",
                    "learning_objectives": [
                        "Create Pandas Series and tabular DataFrames from dictionaries",
                        "Inspect tables with head(), tail(), sample(), info(), and describe()",
                    ],
                    "concept_what": "A Pandas DataFrame is a labeled spreadsheet table in Python with named columns and row indices.",
                    "concept_why": "Unlike raw NumPy arrays, DataFrames can mix text names, categories, dates, and numbers cleanly.",
                    "concept_when": "Whenever working with structured student, sales, or CSV tabular records.",
                    "analogy": "A Series is one labeled column in Excel; a DataFrame is the full Excel worksheet.",
                    "example_code": "import pandas as pd\n\ndf = pd.DataFrame({'name': ['Asha', 'Raj'], 'marks': [88, 92]})\nprint(df.head())",
                    "example_expected_output": "   name  marks\n0  Asha     88\n1   Raj     92",
                    "line_explanations": [
                        {"line": 1, "code": "import pandas as pd", "explanation": "Imports Pandas with standard alias pd."},
                        {"line": 3, "code": "df = pd.DataFrame(...)", "explanation": "Builds a 2-column table from dictionary keys and value lists."},
                    ],
                    "predict_code": "import pandas as pd\ns = pd.Series([10, 20, 30])\nprint(s.sum())",
                    "predict_options": ["60", "30", "20", "[10, 20, 30]"],
                    "predict_answer": "60",
                    "predict_explanation": "s.sum() adds all three Series values: 10 + 20 + 30 = 60.",
                    "summary_takeaways": [
                        "head(n) shows top rows; info() shows types & missing counts; describe() shows summary statistics.",
                    ],
                    "common_mistakes": [
                        "Passing lists of unequal lengths into a DataFrame dictionary.",
                    ],
                    "topics": [
                        {
                            "name": "Pandas Series & DataFrame Creation",
                            "allowed_functions": ["pd.Series", "pd.DataFrame", "head", "tail", "sample", "info", "describe", "print"],
                            "allowed_concepts": ["pandas_import", "series", "dataframe", "explore_dataframe"],
                        }
                    ],
                }
            ],
        },
        {
            "slug": "stage-3-pandas-selection-cleaning",
            "title": "Stage 3B: Selecting, Filtering, Cleaning & CSV Analysis",
            "library": "pandas",
            "stage_number": 3,
            "description": "loc[]/iloc[], filtering, sorting, adding/removing columns, missing values, duplicates, groupby, merging, read_csv().",
            "lessons": [
                {
                    "slug": "pandas-csv-cleaning-groupby",
                    "title": "Reading CSVs, Filtering, Cleaning & GroupBy",
                    "learning_objectives": [
                        "Load attached CSV datasets with pd.read_csv()",
                        "Select rows/columns using loc[] & iloc[], filter rows, and sort results",
                        "Handle missing values, duplicate rows, and summarize groups with groupby()",
                    ],
                    "concept_what": "Real data has missing blanks and needs grouping by category — Pandas turns messy CSVs into clean summaries.",
                    "concept_why": "80% of real-world analytics is loading CSV files, cleaning gaps, filtering criteria, and computing group averages.",
                    "concept_when": "When answering questions from attached CSV datasets.",
                    "analogy": "Like filtering an Excel table by city and creating a PivotTable summary per department.",
                    "example_code": "import pandas as pd\n\ndf = pd.DataFrame({'dept': ['IT', 'HR', 'IT'], 'salary': [50, 40, 70]})\nprint(df.groupby('dept')['salary'].mean())",
                    "example_expected_output": "dept\nHR    40.0\nIT    60.0\nName: salary, dtype: float64",
                    "line_explanations": [
                        {"line": 4, "code": "df.groupby('dept')['salary'].mean()", "explanation": "Splits rows by department and averages salary per group."},
                    ],
                    "predict_code": "import pandas as pd\ndf = pd.DataFrame({'x': [10, 25, 15]})\nprint(len(df[df['x'] > 12]))",
                    "predict_options": ["2", "1", "3", "0"],
                    "predict_answer": "2",
                    "predict_explanation": "Both 25 and 15 satisfy x > 12, giving 2 filtered rows.",
                    "summary_takeaways": [
                        "Use loc[] with row/column labels and iloc[] with integer positions.",
                        "Always verify missing values with isna().sum() before averaging.",
                    ],
                    "common_mistakes": [
                        "Using 'and' instead of '&' between Pandas boolean conditions like (df['a'] > 1) & (df['b'] < 5).",
                    ],
                    "topics": [
                        {
                            "name": "Selecting, Filtering & Sorting (loc/iloc)",
                            "allowed_functions": ["pd.DataFrame", "pd.read_csv", "loc", "iloc", "sort_values", "head", "print"],
                            "allowed_concepts": ["pandas_import", "dataframe", "loc_iloc", "filtering", "sorting", "read_csv"],
                        },
                        {
                            "name": "Data Cleaning, Missing Values & GroupBy",
                            "allowed_functions": ["pd.DataFrame", "pd.read_csv", "isna", "fillna", "dropna", "drop_duplicates", "groupby", "merge", "mean", "sum", "count", "round", "print"],
                            "allowed_concepts": ["pandas_import", "dataframe", "data_cleaning", "missing_values", "groupby", "merging", "read_csv"],
                        },
                    ],
                }
            ],
        },
        {
            "slug": "stage-4-data-visualization",
            "title": "Stage 4: Matplotlib & Seaborn Visualization",
            "library": "matplotlib",
            "stage_number": 4,
            "description": "Line charts, bar charts, pie charts, histograms, scatter plots, labels/titles, and Seaborn statistical plots.",
            "lessons": [
                {
                    "slug": "matplotlib-seaborn-charts",
                    "title": "Charts & Statistical Plots with Matplotlib and Seaborn",
                    "learning_objectives": [
                        "Build clear line, bar, pie, histogram, and scatter charts with Matplotlib",
                        "Add descriptive titles and axis labels to every chart",
                        "Generate Seaborn count plots, box plots, and distribution charts",
                    ],
                    "concept_what": "Charts turn rows of numbers into visual patterns that are effortless to spot.",
                    "concept_why": "Trends, outliers, and group comparisons stand out immediately in a bar or scatter chart.",
                    "concept_when": "When presenting category counts (bar/count), trends over time (line), or distributions (histogram/box).",
                    "analogy": "Instead of reading 500 numbers in a ledger, a bar chart lets you spot the tallest bar in one glance.",
                    "example_code": "import matplotlib.pyplot as plt\n\nmonths = ['Jan', 'Feb', 'Mar']\nsales = [120, 150, 180]\nplt.bar(months, sales)\nplt.title('Monthly Sales')\nplt.xlabel('Month')\nplt.ylabel('Units')\nplt.show()",
                    "example_expected_output": "[Rendered Bar Chart: Monthly Sales]",
                    "line_explanations": [
                        {"line": 5, "code": "plt.bar(months, sales)", "explanation": "Draws vertical bars for each month."},
                        {"line": 6, "code": "plt.title('Monthly Sales')", "explanation": "Adds a readable chart title at the top."},
                    ],
                    "predict_code": "import matplotlib.pyplot as plt\n# Which function creates a scatter plot?",
                    "predict_options": ["plt.scatter(x, y)", "plt.bar(x, y)", "plt.hist(x)", "plt.pie(x)"],
                    "predict_answer": "plt.scatter(x, y)",
                    "predict_explanation": "plt.scatter(x, y) plots individual (x, y) points to show relationships between two variables.",
                    "summary_takeaways": [
                        "Always label axes with xlabel(), ylabel(), and title().",
                    ],
                    "common_mistakes": [
                        "Calling plt.bar() with unequal length x and y sequences.",
                    ],
                    "topics": [
                        {
                            "name": "Matplotlib Core Charts",
                            "allowed_functions": ["plt.plot", "plt.bar", "plt.pie", "plt.hist", "plt.scatter", "plt.title", "plt.xlabel", "plt.ylabel", "plt.figure", "plt.show", "print"],
                            "allowed_concepts": ["matplotlib_import", "line_chart", "bar_chart", "pie_chart", "histogram", "scatter_plot"],
                        },
                        {
                            "name": "Seaborn Statistical Visualization",
                            "allowed_functions": ["sns.countplot", "sns.boxplot", "sns.heatmap", "sns.histplot", "sns.scatterplot", "plt.title", "plt.show", "pd.read_csv", "print"],
                            "allowed_concepts": ["seaborn_import", "matplotlib_import", "pandas_import", "statistical_plots", "read_csv"],
                        },
                    ],
                }
            ],
        },
        {
            "slug": "stage-5-real-world-projects",
            "title": "Stage 5: Real-World Data Analytics Projects",
            "library": "projects",
            "stage_number": 5,
            "description": "Guided & independent projects across Student Performance, Sales, Employee, Customer, Expense & Business EDA.",
            "lessons": [
                {
                    "slug": "real-world-eda-projects",
                    "title": "Applied Exploratory Data Analysis Projects",
                    "learning_objectives": [
                        "Combine Pandas CSV loading, cleaning, GroupBy metrics, and Matplotlib/Seaborn visuals end-to-end",
                        "Answer practical business questions from real tabular datasets",
                    ],
                    "concept_what": "Combine everything you learned into structured real-world dataset investigations.",
                    "concept_why": "Real analytics tasks ask open questions like 'Which category drove top sales after cleaning missing rows?'",
                    "concept_when": "Only after finishing Foundation, NumPy, Pandas, and Visualization.",
                    "analogy": "Moving from driving drills to driving a complete trip on city roads.",
                    "example_code": "import pandas as pd\ndf = pd.read_csv('students.csv')\nprint(df.groupby('batch')['score'].mean().round(2))",
                    "example_expected_output": "Aggregated batch averages from students.csv",
                    "line_explanations": [
                        {"line": 2, "code": "df = pd.read_csv('students.csv')", "explanation": "Reads the assigned synthetic student dataset."},
                        {"line": 3, "code": "df.groupby('batch')['score'].mean().round(2)", "explanation": "Computes mean score rounded to 2 decimal places per batch."},
                    ],
                    "predict_code": "import pandas as pd\n# First step in an EDA project after pd.read_csv()?",
                    "predict_options": ["Inspect df.head(), df.info(), and missing values", "Delete random rows immediately", "Skip checking column names", "Plot without looking at data"],
                    "predict_answer": "Inspect df.head(), df.info(), and missing values",
                    "predict_explanation": "Always inspect rows, data types, and missing entries before computing metrics.",
                    "summary_takeaways": [
                        "Follow a repeatable workflow: Load -> Inspect -> Clean -> Analyze -> Visualize.",
                    ],
                    "common_mistakes": [
                        "Forgetting to handle NaN missing cells before aggregations or plotting.",
                    ],
                    "topics": [
                        {
                            "name": "Real-World Exploratory Data Analysis",
                            "allowed_functions": ["np.array", "np.mean", "np.sum", "pd.read_csv", "pd.DataFrame", "groupby", "fillna", "dropna", "sort_values", "plt.bar", "plt.plot", "plt.title", "plt.show", "sns.countplot", "sns.boxplot", "print"],
                            "allowed_concepts": ["numpy_import", "pandas_import", "matplotlib_import", "seaborn_import", "read_csv", "data_cleaning", "groupby", "eda"],
                        }
                    ],
                }
            ],
        },
    ],
}

SAMPLE_ANALYTICS_DATASETS: List[Dict[str, Any]] = [
    {
        "slug": "student-marks-dataset",
        "name": "Student Marks Dataset",
        "filename": "students.csv",
        "category": "Education",
        "difficulty": "easy",
        "description": "Synthetic student scores across subjects, attendance percentage, and batch groups.",
        "csv_content": (
            "student_id,name,batch,python_marks,maths_marks,attendance_pct\n"
            "S101,Aarav,Batch-A,88,82,94\n"
            "S102,Diya,Batch-A,92,90,97\n"
            "S103,Rohan,Batch-B,74,68,85\n"
            "S104,Sneha,Batch-B,81,79,91\n"
            "S105,Kabir,Batch-A,65,72,80\n"
            "S106,Meera,Batch-B,95,94,98\n"
        ),
    },
    {
        "slug": "sales-dataset",
        "name": "Sales Dataset",
        "filename": "sales.csv",
        "category": "Retail",
        "difficulty": "easy",
        "description": "Monthly store sales across product categories, quantities sold, and revenue.",
        "csv_content": (
            "order_id,month,region,category,units,unit_price\n"
            "1001,Jan,West,Electronics,4,1200\n"
            "1002,Jan,North,Stationery,15,40\n"
            "1003,Feb,West,Furniture,2,3500\n"
            "1004,Feb,South,Electronics,3,1200\n"
            "1005,Mar,North,Furniture,5,3500\n"
            "1006,Mar,South,Stationery,20,40\n"
        ),
    },
    {
        "slug": "employee-dataset",
        "name": "Employee Dataset",
        "filename": "employees.csv",
        "category": "HR",
        "difficulty": "medium",
        "description": "Department-wise synthetic employee tenure, salary, and performance rating (includes missing cells for cleaning).",
        "csv_content": (
            "emp_id,name,department,years_exp,salary,rating\n"
            "E01,Anita,Engineering,3,65000,4.5\n"
            "E02,Vikram,Sales,5,54000,4.1\n"
            "E03,Neha,Engineering,2,58000,\n"
            "E04,Arjun,HR,4,48000,4.0\n"
            "E05,Kiran,Sales,1,42000,3.8\n"
            "E06,Priya,Engineering,6,78000,4.8\n"
        ),
    },
    {
        "slug": "customer-dataset",
        "name": "Customer Dataset",
        "filename": "customers.csv",
        "category": "CRM",
        "difficulty": "medium",
        "description": "Synthetic customer city, signup quarter, membership tier, and total spend.",
        "csv_content": (
            "cust_id,city,tier,orders,total_spend\n"
            "C01,Pune,Gold,12,18400\n"
            "C02,Mumbai,Silver,5,6200\n"
            "C03,Pune,Silver,7,8900\n"
            "C04,Delhi,Gold,15,24100\n"
            "C05,Mumbai,Bronze,2,2100\n"
        ),
    },
    {
        "slug": "expense-dataset",
        "name": "Expense Dataset",
        "filename": "expenses.csv",
        "category": "Finance",
        "difficulty": "easy",
        "description": "Weekly personal/department expense records by category and payment mode.",
        "csv_content": (
            "date,category,amount,payment_mode\n"
            "2026-12-01,Travel,450,UPI\n"
            "2026-12-02,Food,280,Card\n"
            "2026-12-03,Supplies,1200,UPI\n"
            "2026-12-04,Food,310,Cash\n"
            "2026-12-05,Travel,620,Card\n"
        ),
    },
    {
        "slug": "weather-dataset",
        "name": "Weather Dataset",
        "filename": "weather.csv",
        "category": "Environment",
        "difficulty": "easy",
        "description": "Daily city temperature, humidity, and rainfall readings.",
        "csv_content": (
            "day,city,temp_c,humidity_pct,rainfall_mm\n"
            "Mon,Pune,28,55,0\n"
            "Tue,Pune,30,50,0\n"
            "Wed,Mumbai,31,78,12\n"
            "Thu,Mumbai,29,84,25\n"
            "Fri,Pune,27,60,2\n"
        ),
    },
    {
        "slug": "product-inventory-dataset",
        "name": "Product Inventory Dataset",
        "filename": "inventory.csv",
        "category": "Operations",
        "difficulty": "medium",
        "description": "Warehouse stock levels, reorder points, and unit cost.",
        "csv_content": (
            "sku,product_name,category,stock_qty,reorder_level,unit_cost\n"
            "P01,Wireless Mouse,Peripherals,45,15,450\n"
            "P02,Mechanical Keyboard,Peripherals,12,20,1800\n"
            "P03,USB-C Hub,Accessories,30,10,950\n"
            "P04,Laptop Stand,Accessories,8,15,1100\n"
        ),
    },
]

# Normalized function aliases -> library & capability tags
_NUMPY_BASIC_CREATION = {"np.array", "numpy.array"}
_NUMPY_GEN_CREATION = {"np.zeros", "np.ones", "np.arange", "np.linspace", "numpy.zeros", "numpy.ones", "numpy.arange", "numpy.linspace"}
_NUMPY_ATTRS = {"shape", "ndim", "size", "dtype"}
_NUMPY_RESHAPE = {"reshape", "np.reshape"}
_NUMPY_STATS = {"sum", "mean", "min", "max", "std", "np.sum", "np.mean", "np.min", "np.max", "np.std"}
_NUMPY_ADV = {"np.sort", "np.where", "np.random", "random", "sort", "where"}

_PANDAS_EXPLORE = {"pd.Series", "pd.DataFrame", "head", "tail", "sample", "info", "describe"}
_PANDAS_SELECT_CLEAN = {"pd.read_csv", "loc", "iloc", "sort_values", "isna", "isnull", "fillna", "dropna", "drop_duplicates", "groupby", "merge", "count", "round"}

_MPL_FUNCS = {"plt.plot", "plt.bar", "plt.pie", "plt.hist", "plt.scatter", "plt.title", "plt.xlabel", "plt.ylabel", "plt.figure", "plt.show"}
_SNS_FUNCS = {"sns.countplot", "sns.boxplot", "sns.heatmap", "sns.histplot", "sns.scatterplot"}


def resolve_analytics_capabilities(
    *,
    library: str,
    selected_topics: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Build exact allowlist of imports, NumPy/Pandas/Viz methods, and Python syntax from taught topics."""
    allowed_funcs: set[str] = {"print", "len", "type", "int", "float", "str", "list", "range", "round", "sum", "min", "max", "abs", "input"}
    allowed_concepts: set[str] = set()
    topic_names: List[str] = []

    for t in selected_topics:
        if isinstance(t, dict):
            name = str(t.get("name") or "").strip()
            if name:
                topic_names.append(name)
            for fn in t.get("allowed_functions") or []:
                allowed_funcs.add(str(fn).strip())
            for cp in t.get("allowed_concepts") or []:
                allowed_concepts.add(str(cp).strip().lower())
        elif isinstance(t, str) and t.strip():
            topic_names.append(t.strip())

    lib = (library or "numpy").strip().lower()
    t_low = {n.lower() for n in topic_names}

    # Ensure core curriculum topic names imply their standard functions even if called with topic names only
    if "array creation" in t_low:
        allowed_funcs.update(_NUMPY_BASIC_CREATION | _NUMPY_GEN_CREATION)
        allowed_concepts.add("numpy_import")
    if any("introduction to numpy" in x or "np.array" in x for x in t_low):
        allowed_funcs.update(_NUMPY_BASIC_CREATION)
        allowed_concepts.add("numpy_import")
    if "array attributes" in t_low:
        allowed_funcs.update(_NUMPY_BASIC_CREATION | _NUMPY_ATTRS)
        allowed_concepts.add("numpy_import")
    if "indexing" in t_low or "slicing" in t_low:
        allowed_funcs.update(_NUMPY_BASIC_CREATION)
        allowed_concepts.update({"numpy_import", "indexing", "slicing"})
    if "reshape" in t_low:
        allowed_funcs.update(_NUMPY_BASIC_CREATION | _NUMPY_RESHAPE)
        allowed_concepts.update({"numpy_import", "reshape"})
    if "array operations" in t_low:
        allowed_funcs.update(_NUMPY_BASIC_CREATION)
        allowed_concepts.update({"numpy_import", "elementwise_ops"})
    if "statistical operations" in t_low:
        allowed_funcs.update(_NUMPY_BASIC_CREATION | _NUMPY_STATS)
        allowed_concepts.update({"numpy_import", "statistics"})
    if any("boolean" in x or "advanced" in x or "random" in x for x in t_low):
        allowed_funcs.update(_NUMPY_BASIC_CREATION | _NUMPY_ADV)
        allowed_concepts.update({"numpy_import", "boolean_indexing"})
    if "pandas" in lib or any("dataframe" in x or "series" in x for x in t_low):
        allowed_funcs.update(_PANDAS_EXPLORE)
        allowed_concepts.add("pandas_import")
    if any("csv" in x or "clean" in x or "groupby" in x or "loc" in x for x in t_low):
        allowed_funcs.update(_PANDAS_EXPLORE | _PANDAS_SELECT_CLEAN)
        allowed_concepts.update({"pandas_import", "read_csv"})
    if "matplotlib" in lib or "seaborn" in lib or "projects" in lib:
        if "matplotlib" in allowed_concepts or any("matplotlib" in x or "chart" in x for x in t_low) or lib == "matplotlib":
            allowed_funcs.update(_MPL_FUNCS)
            allowed_concepts.add("matplotlib_import")
        if "seaborn" in allowed_concepts or any("seaborn" in x for x in t_low) or lib == "seaborn":
            allowed_funcs.update(_MPL_FUNCS | _SNS_FUNCS)
            allowed_concepts.update({"matplotlib_import", "seaborn_import"})
        if lib == "projects":
            allowed_funcs.update(_NUMPY_BASIC_CREATION | _NUMPY_STATS | _PANDAS_EXPLORE | _PANDAS_SELECT_CLEAN | _MPL_FUNCS | _SNS_FUNCS)
            allowed_concepts.update({"numpy_import", "pandas_import", "matplotlib_import", "seaborn_import", "read_csv"})

    allow_numpy = (
        lib == "numpy"
        or "numpy_import" in allowed_concepts
        or any(f.startswith("np.") or f.startswith("numpy.") for f in allowed_funcs)
    )
    allow_pandas = (
        lib == "pandas"
        or "pandas_import" in allowed_concepts
        or any(f.startswith("pd.") or f.startswith("pandas.") for f in allowed_funcs)
    )
    allow_matplotlib = (
        lib in ("matplotlib", "seaborn", "projects")
        or "matplotlib_import" in allowed_concepts
        or any(f.startswith("plt.") for f in allowed_funcs)
    )
    allow_seaborn = (
        lib in ("seaborn", "projects")
        or "seaborn_import" in allowed_concepts
        or any(f.startswith("sns.") for f in allowed_funcs)
    )

    return {
        "library": lib,
        "topic_names": topic_names,
        "allowed_functions": sorted(allowed_funcs),
        "allowed_concepts": sorted(allowed_concepts),
        "allow_numpy": allow_numpy,
        "allow_pandas": allow_pandas,
        "allow_matplotlib": allow_matplotlib,
        "allow_seaborn": allow_seaborn,
        "allow_split": "split" in allowed_funcs or "split()" in allowed_funcs or allow_pandas,
        "allow_groupby": "groupby" in allowed_funcs or "groupby" in allowed_concepts,
        "allow_merge": "merge" in allowed_funcs or "merging" in allowed_concepts,
        "allow_stats": bool(allowed_funcs & _NUMPY_STATS) or "statistics" in allowed_concepts or allow_pandas,
        "allow_random": any("random" in f for f in allowed_funcs) or "random_generation" in allowed_concepts,
        "allow_boolean_indexing": "boolean_indexing" in allowed_concepts or allow_pandas,
    }


def _collect_ast_functions(tree: ast.AST) -> Tuple[set[str], set[str], List[str]]:
    """Inspect AST imports, qualified calls/attributes (np.mean, df.groupby), and comprehension/advanced syntax."""
    imports: set[str] = set()
    calls: set[str] = set()
    notes: List[str] = []

    alias_map: Dict[str, str] = {"np": "np", "pd": "pd", "plt": "plt", "sns": "sns"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for al in node.names:
                root = al.name.split(".")[0]
                imports.add(root)
                if al.asname:
                    alias_map[al.asname] = (
                        "np" if root == "numpy" else ("pd" if root == "pandas" else ("plt" if al.name == "matplotlib.pyplot" else ("sns" if root == "seaborn" else root)))
                    )
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                root = node.module.split(".")[0]
                imports.add(root)
                if node.module == "matplotlib" and any(a.name == "pyplot" for a in node.names):
                    for a in node.names:
                        if a.name == "pyplot":
                            alias_map[a.asname or "pyplot"] = "plt"

    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                calls.add(node.func.id)
            elif isinstance(node.func, ast.Attribute):
                calls.add(node.func.attr)
                if isinstance(node.func.value, ast.Name):
                    base_name = alias_map.get(node.func.value.id, node.func.value.id)
                    calls.add(f"{base_name}.{node.func.attr}")
                    if node.func.attr == "randint" and isinstance(node.func.value, ast.Attribute):
                        pass
                elif isinstance(node.func.value, ast.Attribute) and isinstance(node.func.value.value, ast.Name):
                    base_name = alias_map.get(node.func.value.value.id, node.func.value.value.id)
                    calls.add(f"{base_name}.{node.func.value.attr}.{node.func.attr}")
        elif isinstance(node, ast.Attribute):
            if node.attr in ("shape", "ndim", "size", "dtype", "loc", "iloc"):
                calls.add(node.attr)
        elif isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name):
            # Detect boolean indexing like arr[arr > 5]
            if isinstance(node.slice, ast.Compare):
                notes.append("boolean_indexing")
        elif isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            notes.append("comprehension")
        elif isinstance(node, ast.Lambda):
            notes.append("lambda")

    return imports, calls, notes


_TEXT_UNAPPROVED_HINTS: List[Tuple[str, re.Pattern, str]] = [
    ("allow_pandas", re.compile(r"\b(?:pandas|dataframe|pd\.read_csv|pd\.series)\b", re.IGNORECASE), "Pandas / DataFrame"),
    ("allow_groupby", re.compile(r"\bgroupby\s*\(", re.IGNORECASE), "groupby()"),
    ("allow_merge", re.compile(r"\b(?:pd\.merge|\.merge\s*\()\b", re.IGNORECASE), "merge()"),
    ("allow_matplotlib", re.compile(r"\b(?:matplotlib|plt\.plot|plt\.bar|plt\.hist|plt\.scatter)\b", re.IGNORECASE), "Matplotlib"),
    ("allow_seaborn", re.compile(r"\b(?:seaborn|sns\.)\b", re.IGNORECASE), "Seaborn"),
]


def validate_analytics_question_curriculum(
    *,
    library: str,
    selected_topics: List[Dict[str, Any]],
    question_type: str,
    difficulty: str,
    question_text: str,
    code_snippet: Optional[str] = None,
    reference_solution: Optional[str] = None,
    starter_code: Optional[str] = None,
) -> Tuple[bool, Optional[str], Dict[str, Any]]:
    """Programmatically verify an analytics question & solution strictly obey the instructor's taught topics & functions."""
    caps = resolve_analytics_capabilities(library=library, selected_topics=selected_topics)
    allowed_set = set(caps["allowed_functions"])

    # Scan question stem & options/snippet text for leaked untaught libraries
    text_blob = "\n".join(p for p in (question_text, code_snippet or "") if p)
    for cap_key, pat, label in _TEXT_UNAPPROVED_HINTS:
        if not caps.get(cap_key, False):
            m = pat.search(text_blob)
            if m:
                err = f"Curriculum violation: Mentions '{label}' ({m.group(0)}), which is not taught/approved in the selected syllabus."
                return False, err, {"curriculum_valid": False, "reason": err, "caps": caps}

    # Check both snippet and reference solution AST
    code_to_check = reference_solution if (reference_solution and reference_solution.strip()) else (code_snippet or "")
    if code_to_check.strip():
        try:
            tree = ast.parse(code_to_check)
        except SyntaxError as exc:
            err = f"Syntax error in code: {exc.msg}"
            return False, err, {"curriculum_valid": False, "reason": err}

        imports, calls, notes = _collect_ast_functions(tree)

        for mod in imports:
            if mod == "sys":
                err = "Curriculum violation: Uses import sys / sys.stdin. Use beginner-friendly input() or inline arrays."
                return False, err, {"curriculum_valid": False, "reason": err}
            if mod == "numpy" and not caps["allow_numpy"]:
                err = "Curriculum violation: Uses NumPy, which is not enabled in the selected topics."
                return False, err, {"curriculum_valid": False, "reason": err}
            if mod == "pandas" and not caps["allow_pandas"]:
                err = "Curriculum violation: Uses Pandas, which has not been taught/approved yet."
                return False, err, {"curriculum_valid": False, "reason": err}
            if mod == "matplotlib" and not caps["allow_matplotlib"]:
                err = "Curriculum violation: Uses Matplotlib, which has not been taught/approved yet."
                return False, err, {"curriculum_valid": False, "reason": err}
            if mod == "seaborn" and not caps["allow_seaborn"]:
                err = "Curriculum violation: Uses Seaborn, which has not been taught/approved yet."
                return False, err, {"curriculum_valid": False, "reason": err}

        if "split" in calls and not caps["allow_split"]:
            err = "Curriculum violation: Uses .split(), which has not been taught in the selected beginner topics."
            return False, err, {"curriculum_valid": False, "reason": err}
        if "groupby" in calls and not caps["allow_groupby"]:
            err = "Curriculum violation: Uses .groupby(), which is outside the selected topics."
            return False, err, {"curriculum_valid": False, "reason": err}
        if "merge" in calls and not caps["allow_merge"]:
            err = "Curriculum violation: Uses .merge(), which is outside the selected topics."
            return False, err, {"curriculum_valid": False, "reason": err}
        if "boolean_indexing" in notes and not caps["allow_boolean_indexing"]:
            err = "Curriculum violation: Uses boolean indexing (arr[arr > x]), which is an Advanced NumPy topic not yet taught."
            return False, err, {"curriculum_valid": False, "reason": err}
        if "comprehension" in notes and "comprehension" not in set(caps["allowed_concepts"]):
            err = "Curriculum violation: Uses comprehension syntax, which is not marked as taught."
            return False, err, {"curriculum_valid": False, "reason": err}
        if "lambda" in notes and "lambda" not in set(caps["allowed_concepts"]):
            err = "Curriculum violation: Uses lambda expressions, which are not marked as taught."
            return False, err, {"curriculum_valid": False, "reason": err}

        # Strict NumPy function check against allowed_functions registry
        for c in calls:
            if c.startswith("np.") or c.startswith("numpy."):
                norm_c = "np." + c.split(".", 1)[1]
                if norm_c not in allowed_set and c not in allowed_set:
                    err = f"Curriculum violation: Uses '{norm_c}()', which is not in the approved functions for the selected topics."
                    return False, err, {"curriculum_valid": False, "reason": err}
            if c.startswith("pd.") or c.startswith("pandas."):
                norm_c = "pd." + c.split(".", 1)[1]
                if not caps["allow_pandas"] or (norm_c not in allowed_set and c not in allowed_set):
                    err = f"Curriculum violation: Uses '{norm_c}()', which is not in the approved Pandas functions."
                    return False, err, {"curriculum_valid": False, "reason": err}
            if c.startswith("plt."):
                if not caps["allow_matplotlib"]:
                    err = f"Curriculum violation: Uses '{c}()', which is outside the selected topics."
                    return False, err, {"curriculum_valid": False, "reason": err}
            if c.startswith("sns."):
                if not caps["allow_seaborn"]:
                    err = f"Curriculum violation: Uses '{c}()', which is outside the selected topics."
                    return False, err, {"curriculum_valid": False, "reason": err}

    # Prevent reference solution leak inside starter_code
    if question_type in ("guided_coding", "independent_coding", "dataset_analysis", "visualization") and starter_code and reference_solution:
        s_clean = re.sub(r"\s+", "", starter_code)
        r_clean = re.sub(r"\s+", "", reference_solution)
        if len(s_clean) > 20 and s_clean == r_clean:
            err = "Starter code cannot be identical to the full reference solution."
            return False, err, {"curriculum_valid": False, "reason": err}

    detected_funcs = sorted(list(_collect_ast_functions(ast.parse(code_to_check))[1])) if code_to_check.strip() else []
    return True, None, {
        "curriculum_valid": True,
        "difficulty": difficulty,
        "library": caps["library"],
        "approved_topics": caps["topic_names"],
        "detected_functions": detected_funcs,
        "notes": "Verified strictly within instructor-approved topics and functions.",
    }
