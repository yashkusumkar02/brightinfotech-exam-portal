export interface CurriculumModuleGroup {
  group: string;
  topics: string[];
}

export const SUPPORTED_LANGUAGES = [
  { id: 'python', label: 'Python', sandboxSupported: true },
  { id: 'java', label: 'Java', sandboxSupported: false },
  { id: 'c', label: 'C', sandboxSupported: false },
  { id: 'cpp', label: 'C++', sandboxSupported: false },
  { id: 'javascript', label: 'JavaScript', sandboxSupported: false },
];

export const CURRICULUM_MODULES: CurriculumModuleGroup[] = [
  {
    group: 'Foundation',
    topics: ['Print Statements', 'Variables', 'Data Types', 'Type Casting', 'Input and Output', 'Operators'],
  },
  {
    group: 'Conditional Statements',
    topics: ['if', 'if-else', 'if-elif-else', 'Nested if', 'Logical Operators', 'Comparison Operators'],
  },
  {
    group: 'Loops',
    topics: ['for loop', 'while loop', 'range()', 'break', 'continue', 'Nested loops'],
  },
  {
    group: 'Data Structures',
    topics: ['Strings', 'Lists', 'Tuples', 'Sets', 'Dictionaries'],
  },
  {
    group: 'Functions',
    topics: ['Function Basics', 'Parameters', 'Arguments', 'Return Statements'],
  },
  {
    group: 'Advanced',
    topics: [
      'File Handling',
      'Exception Handling',
      'List Comprehension',
      'Lambda',
      'map()',
      'filter()',
      'enumerate()',
      'zip()',
    ],
  },
];

export const PRACTICE_QUESTION_TYPES = [
  { id: 'basic_coding', label: 'Basic Coding' },
  { id: 'logic_building', label: 'Logic Building' },
  { id: 'output_prediction', label: 'Output Prediction' },
  { id: 'find_fix_error', label: 'Find and Fix the Error' },
  { id: 'real_world', label: 'Real-World Problem' },
  { id: 'concept_application', label: 'Concept Application' },
];

export const BEGINNER_DEFAULT_TOPICS = [
  'Print Statements',
  'Variables',
  'Data Types',
  'Type Casting',
  'Input and Output',
  'Operators',
  'if',
  'if-else',
  'for loop',
  'range()',
];
