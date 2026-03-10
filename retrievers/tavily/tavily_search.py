# Tavily API Retriever

# libraries
import os
from typing import Literal, Sequence, Optional
import requests
import json
from tavily import TavilyClient


class TavilySearch:
    """
    Tavily API Retriever
    """

    def __init__(self, query, headers=None, topic="general", query_domains=None):
        """
        Initializes the TavilySearch object.

        Args:
            query (str): The search query string.
            headers (dict, optional): Additional headers to include in the request. Defaults to None.
            topic (str, optional): The topic for the search. Defaults to "general".
            query_domains (list, optional): List of domains to include in the search. Defaults to None.
        """
        self.query = query
        self.headers = headers or {}
        self.topic = topic
        self.api_key = self.get_api_key()
        if self.api_key:
            self.client = TavilyClient(self.api_key)
        else:
            self.client = None
            print("Warning: Tavily API key is not set. TavilySearch will not function.") # Use print for immediate feedback if client is none
        self.query_domains = query_domains or None

    def get_api_key(self):
        """
        Gets the Tavily API key
        Returns:
            str: The Tavily API key, or an empty string if not found.
        """
        api_key = self.headers.get("tavily_api_key")
        if not api_key:
            try:
                api_key = os.environ["TAVILY_API_KEY"]
            except KeyError:
                import logging
                logger = logging.getLogger(__name__)
                logger.warning("TAVILY_API_KEY environment variable not set. TavilySearch will be disabled.")
                return ""
        return api_key

    def search(self, max_results=10, search_depth: Literal["basic", "advanced"] = "basic"):
        """
        Searches the query using the Tavily client.
        
        Args:
            max_results (int): The maximum number of results to return.
            search_depth (str): The depth of the search, either "basic" or "advanced".

        Returns:
            list: A list of search results.
        """
        if not self.client:
            print("Error: Tavily client is not initialized due to missing API key.")
            return []
            
        try:
            # Search the query
            results = self.client.search(
                self.query,
                search_depth=search_depth,
                max_results=max_results,
                topic=self.topic,
                include_domains=self.query_domains,
            )
            
            sources = results.get("results", [])
            if not sources:
                print("Warning: No results found with Tavily API search.")
                return []
                
            # Return the results
            search_response = [
                {"href": obj["url"], "body": obj["content"]} for obj in sources
            ]
        except Exception as e:
            print(f"Error: An unexpected error occurred during Tavily search: {e}. Failed fetching sources.")
            # This will help debug the "432 Client Error" by printing the actual exception
            search_response = []
            
        return search_response

